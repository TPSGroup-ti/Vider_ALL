from __future__ import annotations

import json
import math
import re
import uuid

from brilla_omnia.core import PermissionDenied


class KnowledgeStore:
    """SQLite document retrieval with optional dense vectors and a lightweight entity graph."""

    def __init__(self, core):
        self.core = core
        with core._lock:
            core._conn.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_documents (
              id TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL,
              source TEXT NOT NULL, embedding TEXT, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS graph_entities (
              id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, entity_type TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS graph_edges (
              id TEXT PRIMARY KEY, source_id TEXT NOT NULL, relation TEXT NOT NULL,
              target_id TEXT NOT NULL, properties TEXT NOT NULL,
              UNIQUE(source_id, relation, target_id)
            );
            CREATE TABLE IF NOT EXISTS mcp_calls (
              id TEXT PRIMARY KEY, endpoint TEXT NOT NULL, tool_name TEXT NOT NULL,
              arguments TEXT NOT NULL, api_key_env TEXT, status TEXT NOT NULL,
              requested_by TEXT NOT NULL, approved_by TEXT, result TEXT, created_at TEXT NOT NULL
            );
            """)
            core._conn.commit()

    @staticmethod
    def _vector(value):
        if value is None:
            return None
        if not isinstance(value, list) or not value or len(value) > 10000:
            raise ValueError("Embedding must be a non-empty numeric vector")
        vector = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
                raise ValueError("Embedding values must be finite numbers")
            vector.append(float(item))
        return vector

    def add_document(self, *, title: str, text: str, source: str = "user",
                     embedding: list[float] | None = None, actor: str) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may add knowledge documents")
        if not title.strip() or not text.strip():
            raise ValueError("Document title and text are required")
        if len(text) > 500000:
            raise ValueError("Document exceeds 500000 characters")
        vector = self._vector(embedding)
        doc_id = "doc_" + uuid.uuid4().hex[:12]
        with self.core._lock:
            self.core._conn.execute(
                "INSERT INTO knowledge_documents VALUES(?,?,?,?,?,?)",
                (doc_id, title.strip(), text, source[:200],
                 json.dumps(vector) if vector is not None else None, self.core._now()),
            )
            self.core._audit(actor, "knowledge.document_added", doc_id, {"source": source[:200]})
        return {"id": doc_id, "title": title.strip(), "source": source}

    @staticmethod
    def _cosine(left, right):
        if len(left) != len(right):
            raise ValueError("Embedding dimension mismatch")
        denominator = math.sqrt(sum(x*x for x in left) * sum(y*y for y in right))
        return sum(x*y for x, y in zip(left, right)) / denominator if denominator else 0.0

    def search(self, query: str, *, embedding: list[float] | None = None, limit: int = 8) -> list[dict]:
        query_vector = self._vector(embedding)
        terms = set(re.findall(r"[\w-]{2,}", query.lower()))
        with self.core._lock:
            rows = self.core._conn.execute(
                "SELECT * FROM knowledge_documents ORDER BY created_at DESC"
            ).fetchall()
        ranked = []
        for row in rows:
            text = row["title"] + " " + row["text"]
            words = set(re.findall(r"[\w-]{2,}", text.lower()))
            keyword_score = len(terms & words) / max(1, len(terms))
            vector_score = 0.0
            if query_vector is not None and row["embedding"]:
                stored = json.loads(row["embedding"])
                vector_score = max(0.0, self._cosine(query_vector, stored))
            score = (0.4 * keyword_score + 0.6 * vector_score) if query_vector is not None else keyword_score
            if score > 0:
                ranked.append((score, {
                    "id": row["id"], "title": row["title"], "text": row["text"],
                    "source": row["source"], "score": round(score, 6)
                }))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in ranked[:max(1, min(limit, 50))]]

    def add_relation(self, source: str, relation: str, target: str, *,
                     source_type: str = "concept", target_type: str = "concept",
                     actor: str) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may modify the knowledge graph")
        if not source.strip() or not relation.strip() or not target.strip():
            raise ValueError("Source, relation and target are required")
        with self.core._lock:
            for name, kind in ((source.strip(), source_type), (target.strip(), target_type)):
                self.core._conn.execute(
                    "INSERT INTO graph_entities(id,name,entity_type) VALUES(?,?,?) "
                    "ON CONFLICT(name) DO NOTHING",
                    ("ent_" + uuid.uuid4().hex[:12], name, kind),
                )
            src = self.core._conn.execute("SELECT id FROM graph_entities WHERE name=?", (source.strip(),)).fetchone()
            dst = self.core._conn.execute("SELECT id FROM graph_entities WHERE name=?", (target.strip(),)).fetchone()
            self.core._conn.execute(
                "INSERT OR IGNORE INTO graph_edges VALUES(?,?,?,?,?)",
                ("edge_" + uuid.uuid4().hex[:12], src["id"], relation.strip(), dst["id"], "{}"),
            )
            self.core._audit(actor, "knowledge.graph_relation_added", source.strip(),
                             {"relation": relation.strip(), "target": target.strip()})
        return {"source": source.strip(), "relation": relation.strip(), "target": target.strip()}

    def graph(self, entity: str | None = None) -> dict:
        with self.core._lock:
            if entity:
                rows = self.core._conn.execute(
                    "SELECT s.name AS source, e.relation, t.name AS target "
                    "FROM graph_edges e JOIN graph_entities s ON s.id=e.source_id "
                    "JOIN graph_entities t ON t.id=e.target_id WHERE s.name=? OR t.name=?",
                    (entity, entity),
                ).fetchall()
            else:
                rows = self.core._conn.execute(
                    "SELECT s.name AS source, e.relation, t.name AS target "
                    "FROM graph_edges e JOIN graph_entities s ON s.id=e.source_id "
                    "JOIN graph_entities t ON t.id=e.target_id"
                ).fetchall()
            edges = [dict(row) for row in rows]
            names = sorted({edge["source"] for edge in edges} | {edge["target"] for edge in edges})
        return {"entities": names, "edges": edges}

    def create_mcp_call(self, *, endpoint: str, tool_name: str, arguments: dict,
                        api_key_env: str | None, actor: str) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may request MCP tool execution")
        call_id = "mcp_" + uuid.uuid4().hex[:12]
        with self.core._lock:
            self.core._conn.execute(
                "INSERT INTO mcp_calls VALUES(?,?,?,?,?,'awaiting_approval',?,NULL,NULL,?)",
                (call_id, endpoint, tool_name, json.dumps(arguments), api_key_env, actor, self.core._now()),
            )
            self.core._audit(actor, "mcp.call_requested", call_id, {"tool": tool_name})
        return {"id": call_id, "status": "awaiting_approval", "tool_name": tool_name}

    def get_mcp_call(self, call_id: str):
        with self.core._lock:
            row = self.core._conn.execute("SELECT * FROM mcp_calls WHERE id=?", (call_id,)).fetchone()
        return dict(row) if row else None

    def mark_mcp_call(self, call_id: str, *, actor: str, status: str,
                      result: dict | None = None) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may approve MCP tool execution")
        if status not in {"executing", "succeeded", "failed"}:
            raise ValueError("Invalid MCP call status")
        with self.core._lock:
            self.core._conn.execute(
                "UPDATE mcp_calls SET status=?, approved_by=?, result=? WHERE id=?",
                (status, actor, json.dumps(result, ensure_ascii=False) if result is not None else None, call_id),
            )
            self.core._audit(actor, "mcp.call_" + status, call_id, {})
        return self.get_mcp_call(call_id)
