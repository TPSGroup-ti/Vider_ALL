from __future__ import annotations

import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class ScientificDiscovery:
    """Records falsifiable hypotheses and sourced observations; does not run arbitrary code."""

    def __init__(self, db_path: str, *, owner_id: str = "creator"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.owner_id = owner_id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript("""
        CREATE TABLE IF NOT EXISTS agi_hypotheses (
          id TEXT PRIMARY KEY, statement TEXT NOT NULL, rationale TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS agi_observations (
          id TEXT PRIMARY KEY, hypothesis_id TEXT NOT NULL, observation TEXT NOT NULL,
          supports INTEGER NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(hypothesis_id) REFERENCES agi_hypotheses(id)
        );
        """)
        self._conn.commit()

    def register_hypothesis(self, statement: str, *, rationale: str, actor: str) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner authorization is required")
        statement, rationale = statement.strip(), rationale.strip()
        if not statement or not rationale or len(statement) > 2000 or len(rationale) > 4000:
            raise ValueError("A concise hypothesis and rationale are required")
        item = {"id": "hyp_" + uuid.uuid4().hex, "statement": statement,
                "rationale": rationale, "created_at": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self._conn.execute("INSERT INTO agi_hypotheses VALUES(?,?,?,?)",
                (item["id"], statement, rationale, item["created_at"]))
            self._conn.commit()
        return item

    def record_observation(self, hypothesis_id: str, *, observation: str, supports: bool,
                           source: str, actor: str) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner authorization is required")
        if not isinstance(supports, bool) or not observation.strip() or not source.strip():
            raise ValueError("Observation, source, and a boolean assessment are required")
        with self._lock:
            if not self._conn.execute("SELECT 1 FROM agi_hypotheses WHERE id=?", (hypothesis_id,)).fetchone():
                raise KeyError("Hypothesis not found")
            item = {"id": "obs_" + uuid.uuid4().hex, "hypothesis_id": hypothesis_id,
                    "observation": observation.strip(), "supports": supports,
                    "source": source.strip(), "created_at": datetime.now(timezone.utc).isoformat()}
            self._conn.execute("INSERT INTO agi_observations VALUES(?,?,?,?,?,?)",
                (item["id"], hypothesis_id, item["observation"], int(supports), item["source"], item["created_at"]))
            self._conn.commit()
        return item

    def assess(self, hypothesis_id: str) -> dict:
        with self._lock:
            hypothesis = self._conn.execute("SELECT * FROM agi_hypotheses WHERE id=?", (hypothesis_id,)).fetchone()
            if not hypothesis:
                raise KeyError("Hypothesis not found")
            observations = self._conn.execute(
                "SELECT * FROM agi_observations WHERE hypothesis_id=? ORDER BY created_at",
                (hypothesis_id,)).fetchall()
        outcomes = {bool(row["supports"]) for row in observations}
        status = "supported" if outcomes == {True} else "refuted" if outcomes == {False} else "inconclusive"
        return {"hypothesis": dict(hypothesis), "status": status,
                "observation_count": len(observations),
                "observations": [dict(row) for row in observations]}
