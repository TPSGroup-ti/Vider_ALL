from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class ContinuousLearner:
    """Stores consented feedback as reviewable candidates, never self-trains silently."""

    def __init__(self, db_path: str, *, owner_id: str = "creator"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.owner_id = owner_id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("""CREATE TABLE IF NOT EXISTS learning_insights (
            id TEXT PRIMARY KEY, task_id TEXT NOT NULL, feedback TEXT NOT NULL,
            rating INTEGER NOT NULL, actor TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, reviewed_by TEXT
        )""")
        self._conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def record_feedback(self, *, task_id: str, feedback: str, rating: int,
                        actor: str, consent: bool) -> dict:
        if not consent:
            raise PermissionError("Explicit consent is required to retain feedback")
        if not task_id.strip() or not feedback.strip() or len(feedback) > 10000:
            raise ValueError("Task ID and feedback are required")
        if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
            raise ValueError("Rating must be an integer from 1 to 5")
        item_id = "ins_" + uuid.uuid4().hex
        with self._lock:
            self._conn.execute("INSERT INTO learning_insights VALUES(?,?,?,?,?,?,?,NULL)",
                (item_id, task_id, feedback, rating, actor, "pending_review", self._now()))
            self._conn.commit()
        return self.get_insight(item_id)

    def get_insight(self, insight_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM learning_insights WHERE id=?", (insight_id,)).fetchone()
        return dict(row) if row else None

    def approve_insight(self, insight_id: str, *, actor: str) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner approval is required")
        with self._lock:
            row = self._conn.execute("SELECT status FROM learning_insights WHERE id=?", (insight_id,)).fetchone()
            if not row:
                raise KeyError("Learning insight not found")
            if row["status"] != "pending_review":
                raise ValueError("Only pending insights can be approved")
            self._conn.execute("UPDATE learning_insights SET status='approved', reviewed_by=? WHERE id=?",
                               (actor, insight_id))
            self._conn.commit()
        return self.get_insight(insight_id)

    def approved_insights(self, query: str | None = None, limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        sql = "SELECT * FROM learning_insights WHERE status='approved'"
        args: list[object] = []
        if query and query.strip():
            sql += " AND feedback LIKE ?"
            args.append("%" + query.strip()[:200] + "%")
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            return [dict(row) for row in self._conn.execute(sql, args).fetchall()]
