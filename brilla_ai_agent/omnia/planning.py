from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class PlanValidationError(ValueError):
    pass


class AutonomousPlanner:
    """Persistent DAG planner. Planning is separate from execution and requires owner approval."""

    def __init__(self, db_path: str, *, owner_id: str = "creator"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.owner_id = owner_id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript("""
        CREATE TABLE IF NOT EXISTS agi_plans (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS agi_plan_steps (
          plan_id TEXT NOT NULL, step_id TEXT NOT NULL, title TEXT NOT NULL,
          depends_on TEXT NOT NULL, status TEXT NOT NULL,
          PRIMARY KEY(plan_id, step_id), FOREIGN KEY(plan_id) REFERENCES agi_plans(id)
        );
        """)
        self._conn.commit()

    @staticmethod
    def _validate(steps: list[dict]) -> list[dict]:
        if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
            raise PlanValidationError("A plan must contain 1 to 100 steps")
        normalized, seen = [], set()
        for raw in steps:
            if not isinstance(raw, dict):
                raise PlanValidationError("Each step must be an object")
            sid, title, deps = str(raw.get("id", "")).strip(), str(raw.get("title", "")).strip(), raw.get("depends_on", [])
            if not sid or sid in seen or len(sid) > 80 or not title or len(title) > 240:
                raise PlanValidationError("Step IDs must be unique and titles must be non-empty")
            if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
                raise PlanValidationError("depends_on must be a list of step IDs")
            if len(set(deps)) != len(deps) or sid in deps:
                raise PlanValidationError("Dependencies must be unique and cannot include self")
            seen.add(sid)
            normalized.append({"id": sid, "title": title, "depends_on": deps})
        graph = {step["id"]: step["depends_on"] for step in normalized}
        for deps in graph.values():
            if set(deps) - seen:
                raise PlanValidationError("Unknown dependency")
        visiting, visited = set(), set()
        def visit(node):
            if node in visiting:
                raise PlanValidationError("Plan dependencies contain a cycle")
            if node in visited:
                return
            visiting.add(node)
            for dep in graph[node]:
                visit(dep)
            visiting.remove(node)
            visited.add(node)
        for node in graph:
            visit(node)
        return normalized

    def create_plan(self, goal: str, steps: list[dict], *, actor: str) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner authorization is required")
        goal = goal.strip() if isinstance(goal, str) else ""
        if not goal or len(goal) > 4000:
            raise PlanValidationError("Goal must be 1 to 4000 characters")
        normalized = self._validate(steps)
        plan_id, now = "agi_plan_" + uuid.uuid4().hex, datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute("INSERT INTO agi_plans VALUES(?,?,'awaiting_approval',?)", (plan_id, goal, now))
            for step in normalized:
                self._conn.execute("INSERT INTO agi_plan_steps VALUES(?,?,?,?, 'pending')",
                    (plan_id, step["id"], step["title"], json.dumps(step["depends_on"])))
            self._conn.commit()
        return self.get_plan(plan_id)

    def get_plan(self, plan_id: str) -> dict | None:
        with self._lock:
            plan = self._conn.execute("SELECT * FROM agi_plans WHERE id=?", (plan_id,)).fetchone()
            if not plan:
                return None
            steps = self._conn.execute("SELECT * FROM agi_plan_steps WHERE plan_id=? ORDER BY rowid", (plan_id,)).fetchall()
        return {**dict(plan), "steps": [{**dict(row), "depends_on": json.loads(row["depends_on"])} for row in steps]}

    def approve_plan(self, plan_id: str, *, actor: str) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner approval is required")
        with self._lock:
            row = self._conn.execute("SELECT status FROM agi_plans WHERE id=?", (plan_id,)).fetchone()
            if not row:
                raise KeyError("Plan not found")
            if row["status"] != "awaiting_approval":
                raise ValueError("Plan is not awaiting approval")
            self._conn.execute("UPDATE agi_plans SET status='approved' WHERE id=?", (plan_id,))
            self._conn.commit()
        return self.get_plan(plan_id)

    def claim_next_step(self, plan_id: str, *, actor: str) -> dict | None:
        if actor != self.owner_id:
            raise PermissionError("Owner authorization is required")
        with self._lock:
            plan = self._conn.execute("SELECT status FROM agi_plans WHERE id=?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            if plan["status"] != "approved":
                raise PermissionError("Plan must be approved before steps can be claimed")
            rows = self._conn.execute("SELECT * FROM agi_plan_steps WHERE plan_id=? ORDER BY rowid", (plan_id,)).fetchall()
            statuses = {row["step_id"]: row["status"] for row in rows}
            for row in rows:
                deps = json.loads(row["depends_on"])
                if row["status"] == "pending" and all(statuses.get(dep) == "succeeded" for dep in deps):
                    self._conn.execute("UPDATE agi_plan_steps SET status='running' WHERE plan_id=? AND step_id=?",
                                       (plan_id, row["step_id"]))
                    self._conn.commit()
                    return {**dict(row), "status": "running", "depends_on": deps}
            return None
