from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any


class PlanValidationError(ValueError):
    pass


class PermissionDenied(PermissionError):
    pass


class CognitiveRuntime:
    """Durable, bounded task-graph runtime. Planning never executes external tools."""

    MAX_STEPS = 20
    MAX_GOAL_LENGTH = 4000
    MAX_TITLE_LENGTH = 240

    def __init__(self, db_path: str = "data/omnia.db", creator_id: str = "creator"):
        self.creator_id = creator_id
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript("""
        CREATE TABLE IF NOT EXISTS cognition_plans (
          id TEXT PRIMARY KEY, goal TEXT NOT NULL, status TEXT NOT NULL,
          created_by TEXT NOT NULL, approved_by TEXT, created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cognition_steps (
          plan_id TEXT NOT NULL, step_id TEXT NOT NULL, ordinal INTEGER NOT NULL,
          title TEXT NOT NULL, depends_on TEXT NOT NULL, status TEXT NOT NULL,
          result TEXT, error TEXT, updated_at TEXT NOT NULL,
          PRIMARY KEY(plan_id, step_id),
          FOREIGN KEY(plan_id) REFERENCES cognition_plans(id)
        );
        CREATE INDEX IF NOT EXISTS idx_cognition_steps_status
          ON cognition_steps(plan_id, status, ordinal);
        CREATE TABLE IF NOT EXISTS cognition_events (
          id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
        self._conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _creator(self, actor: str) -> None:
        if actor != self.creator_id:
            raise PermissionDenied("Only the creator may approve or advance cognitive plans")

    def _event(self, plan_id: str, actor: str, action: str, details: dict[str, Any] | None = None) -> None:
        self._conn.execute(
            "INSERT INTO cognition_events VALUES(?,?,?,?,?,?)",
            (uuid.uuid4().hex, plan_id, actor, action,
             json.dumps(details or {}, ensure_ascii=False), self._now()),
        )

    @classmethod
    def _validate_steps(cls, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not isinstance(steps, list) or not steps or len(steps) > cls.MAX_STEPS:
            raise PlanValidationError(f"A plan must contain 1 to {cls.MAX_STEPS} steps")
        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in steps:
            if not isinstance(raw, dict):
                raise PlanValidationError("Each step must be an object")
            step_id = str(raw.get("id", "")).strip()
            title = str(raw.get("title", "")).strip()
            deps = raw.get("depends_on", [])
            if not step_id or len(step_id) > 80 or step_id in seen:
                raise PlanValidationError("Step IDs must be unique, non-empty, and at most 80 characters")
            if not title or len(title) > cls.MAX_TITLE_LENGTH:
                raise PlanValidationError("Step titles must be 1 to 240 characters")
            if not isinstance(deps, list) or any(not isinstance(dep, str) for dep in deps):
                raise PlanValidationError("depends_on must be a list of step IDs")
            if len(set(deps)) != len(deps) or step_id in deps:
                raise PlanValidationError("Dependencies must be unique and cannot include the step itself")
            seen.add(step_id)
            normalized.append({"id": step_id, "title": title, "depends_on": deps})
        for step in normalized:
            unknown = set(step["depends_on"]) - seen
            if unknown:
                raise PlanValidationError("Unknown dependencies: " + ", ".join(sorted(unknown)))

        graph = {step["id"]: step["depends_on"] for step in normalized}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> None:
            if node in visiting:
                raise PlanValidationError("Plan dependencies contain a cycle")
            if node in visited:
                return
            visiting.add(node)
            for dependency in graph[node]:
                visit(dependency)
            visiting.remove(node)
            visited.add(node)

        for node in graph:
            visit(node)
        return normalized

    def create_plan(self, goal: str, steps: list[dict[str, Any]], *, actor: str) -> dict:
        self._creator(actor)
        goal = goal.strip() if isinstance(goal, str) else ""
        if not goal or len(goal) > self.MAX_GOAL_LENGTH:
            raise PlanValidationError("Goal must be 1 to 4000 characters")
        normalized = self._validate_steps(steps)
        plan_id, timestamp = "plan_" + uuid.uuid4().hex[:16], self._now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO cognition_plans VALUES(?,?, 'awaiting_approval', ?, NULL, ?, ?)",
                (plan_id, goal, actor, timestamp, timestamp),
            )
            for ordinal, step in enumerate(normalized):
                self._conn.execute(
                    "INSERT INTO cognition_steps VALUES(?,?,?,?,?,'pending',NULL,NULL,?)",
                    (plan_id, step["id"], ordinal, step["title"],
                     json.dumps(step["depends_on"]), timestamp),
                )
            self._event(plan_id, actor, "plan.created", {"step_count": len(normalized)})
            self._conn.commit()
        return self.get_plan(plan_id)

    def approve_plan(self, plan_id: str, *, actor: str) -> dict:
        self._creator(actor)
        with self._lock:
            plan = self._conn.execute("SELECT * FROM cognition_plans WHERE id=?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            if plan["status"] != "awaiting_approval":
                raise ValueError("Plan is not awaiting approval")
            self._conn.execute(
                "UPDATE cognition_plans SET status='approved', approved_by=?, updated_at=? WHERE id=?",
                (actor, self._now(), plan_id),
            )
            self._event(plan_id, actor, "plan.approved")
            self._conn.commit()
        return self.get_plan(plan_id)

    def claim_next_step(self, plan_id: str, *, actor: str) -> dict | None:
        self._creator(actor)
        with self._lock:
            plan = self._conn.execute("SELECT * FROM cognition_plans WHERE id=?", (plan_id,)).fetchone()
            if not plan:
                raise KeyError("Plan not found")
            if plan["status"] != "approved":
                raise PermissionDenied("Plan must be approved before execution")
            rows = self._conn.execute(
                "SELECT * FROM cognition_steps WHERE plan_id=? ORDER BY ordinal", (plan_id,)
            ).fetchall()
            by_id = {row["step_id"]: row for row in rows}
            selected = None
            for row in rows:
                if row["status"] != "pending":
                    continue
                deps = json.loads(row["depends_on"])
                if all(by_id[dep]["status"] == "succeeded" for dep in deps):
                    selected = row
                    break
            if selected is None:
                if rows and all(row["status"] == "succeeded" for row in rows):
                    self._conn.execute(
                        "UPDATE cognition_plans SET status='completed', updated_at=? WHERE id=?",
                        (self._now(), plan_id),
                    )
                    self._event(plan_id, actor, "plan.completed")
                    self._conn.commit()
                return None
            timestamp = self._now()
            self._conn.execute(
                "UPDATE cognition_steps SET status='running', updated_at=? WHERE plan_id=? AND step_id=? AND status='pending'",
                (timestamp, plan_id, selected["step_id"]),
            )
            self._event(plan_id, actor, "step.claimed", {"step_id": selected["step_id"]})
            self._conn.execute("UPDATE cognition_plans SET updated_at=? WHERE id=?", (timestamp, plan_id))
            self._conn.commit()
            return self._step_dict(self._conn.execute(
                "SELECT * FROM cognition_steps WHERE plan_id=? AND step_id=?",
                (plan_id, selected["step_id"]),
            ).fetchone())

    def complete_step(self, plan_id: str, step_id: str, *, actor: str,
                      result: dict[str, Any] | None = None) -> dict:
        self._creator(actor)
        serialized = json.dumps(result or {}, ensure_ascii=False, default=str)
        if len(serialized) > 100_000:
            raise PlanValidationError("Step result exceeds 100 KB")
        with self._lock:
            row = self._conn.execute(
                "SELECT status FROM cognition_steps WHERE plan_id=? AND step_id=?",
                (plan_id, step_id),
            ).fetchone()
            if not row:
                raise KeyError("Step not found")
            if row["status"] != "running":
                raise ValueError("Only a running step can be completed")
            timestamp = self._now()
            self._conn.execute(
                "UPDATE cognition_steps SET status='succeeded', result=?, error=NULL, updated_at=? WHERE plan_id=? AND step_id=?",
                (serialized, timestamp, plan_id, step_id),
            )
            self._event(plan_id, actor, "step.completed", {"step_id": step_id})
            self._conn.execute("UPDATE cognition_plans SET updated_at=? WHERE id=?", (timestamp, plan_id))
            self._conn.commit()
        return self.get_plan(plan_id)

    @staticmethod
    def _step_dict(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["id"] = data.pop("step_id")
        data["depends_on"] = json.loads(data["depends_on"])
        data["result"] = json.loads(data["result"]) if data["result"] else None
        return data

    def get_plan(self, plan_id: str) -> dict | None:
        with self._lock:
            plan = self._conn.execute("SELECT * FROM cognition_plans WHERE id=?", (plan_id,)).fetchone()
            if not plan:
                return None
            steps = self._conn.execute(
                "SELECT * FROM cognition_steps WHERE plan_id=? ORDER BY ordinal", (plan_id,)
            ).fetchall()
            events = self._conn.execute(
                "SELECT actor, action, details, created_at FROM cognition_events WHERE plan_id=? ORDER BY created_at",
                (plan_id,),
            ).fetchall()
        return {
            **dict(plan),
            "steps": [self._step_dict(row) for row in steps],
            "events": [{**dict(event), "details": json.loads(event["details"])} for event in events],
        }
