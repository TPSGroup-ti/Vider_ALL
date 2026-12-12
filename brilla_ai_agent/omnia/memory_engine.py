from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class LongTermMemory:
    """Persistent, provenance-preserving lexical memory; vector search is a later adapter."""

    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("""CREATE TABLE IF NOT EXISTS long_term_memories (
            id TEXT PRIMARY KEY, content TEXT NOT NULL, source TEXT NOT NULL,
            category TEXT NOT NULL, tags TEXT NOT NULL, created_at TEXT NOT NULL
        )""")
        self._conn.commit()

    def remember(self, content: str, *, source: str, category: str = "general",
                 tags: list[str] | None = None) -> dict:
        content = content.strip() if isinstance(content, str) else ""
        source = source.strip() if isinstance(source, str) else ""
        if not content or len(content) > 50000 or not source or len(source) > 500:
            raise ValueError("Content and provenance source are required")
        normalized_tags = sorted({str(tag).strip().lower()[:80] for tag in (tags or []) if str(tag).strip()})
        item = {"id": "mem_" + uuid.uuid4().hex, "content": content, "source": source,
                "category": category[:80], "tags": normalized_tags,
                "created_at": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self._conn.execute("INSERT INTO long_term_memories VALUES(?,?,?,?,?,?)",
                (item["id"], item["content"], item["source"], item["category"],
                 json.dumps(normalized_tags), item["created_at"]))
            self._conn.commit()
        return item

    def search(self, query: str, *, limit: int = 10) -> list[dict]:
        query = query.strip() if isinstance(query, str) else ""
        if not query:
            raise ValueError("Search query is required")
        limit = max(1, min(int(limit), 50))
        terms = [term for term in query.lower().split() if term]
        where = " OR ".join("LOWER(content) LIKE ?" for _ in terms)
        params = ["%" + term[:100] + "%" for term in terms]
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM long_term_memories WHERE {where} ORDER BY created_at DESC LIMIT ?",
                (*params, limit)).fetchall()
        return [{**dict(row), "tags": json.loads(row["tags"])} for row in rows]
