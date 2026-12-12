from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse


class ApprovalRequired(RuntimeError):
    pass


class PermissionDenied(PermissionError):
    pass


class OmniaCore:
    """Persistent registry, task planner, approval gate, memory and audit log."""

    def __init__(self, db_path: str = "data/omnia.db", creator_id: str | None = None):
        self.creator_id = creator_id or os.getenv("OMNIA_CREATOR_ID", "creator")
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript("""
        CREATE TABLE IF NOT EXISTS providers (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, model TEXT NOT NULL,
          endpoint TEXT NOT NULL, api_key_env TEXT NOT NULL,
          capabilities TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, prompt TEXT NOT NULL, capability TEXT NOT NULL,
          requester TEXT NOT NULL, provider_id TEXT, status TEXT NOT NULL,
          approved_by TEXT, result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memories (
          id TEXT PRIMARY KEY, content TEXT NOT NULL, category TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
          id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
          target TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS policies (
          id INTEGER PRIMARY KEY CHECK(id=1), allow_auto_execution INTEGER NOT NULL DEFAULT 0
        );
        INSERT OR IGNORE INTO policies(id, allow_auto_execution) VALUES(1, 0);
        """)
        self._conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _audit(self, actor: str, action: str, target: str, details: dict | None = None) -> None:
        self._conn.execute(
            "INSERT INTO audit VALUES(?,?,?,?,?,?)",
            (uuid.uuid4().hex, actor, action, target,
             json.dumps(details or {}, ensure_ascii=False), self._now()),
        )
        self._conn.commit()

    @staticmethod
    def _validate_endpoint(endpoint: str) -> str:
        parsed = urlparse(endpoint)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Provider endpoint must be HTTPS and must not contain embedded credentials")
        allowed = {x.strip().lower() for x in os.getenv("OMNIA_ALLOWED_HOSTS", "").split(",") if x.strip()}
        if not allowed:
            raise ValueError("OMNIA_ALLOWED_HOSTS must contain an explicit provider hostname allowlist")
        if parsed.hostname.lower() not in allowed:
            raise ValueError("Provider host is not in OMNIA_ALLOWED_HOSTS")
        return endpoint.rstrip("/")

    def register_provider(self, *, name: str, model: str, endpoint: str,
                          api_key_env: str, capabilities: list[str], actor: str | None = None) -> dict:
        actor = actor or self.creator_id
        if actor != self.creator_id:
            raise PermissionDenied("Only the creator may register providers")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{2,100}", api_key_env):
            raise ValueError("api_key_env must be an environment-variable name")
        endpoint = self._validate_endpoint(endpoint)
        if not capabilities:
            raise ValueError("At least one capability is required")
        provider_id = "prov_" + uuid.uuid4().hex[:12]
        with self._lock:
            self._conn.execute(
                "INSERT INTO providers VALUES(?,?,?,?,?,?,1,?)",
                (provider_id, name, model, endpoint, api_key_env,
                 json.dumps(sorted(set(capabilities))), self._now()),
            )
            self._audit(actor, "provider.registered", provider_id, {"name": name, "capabilities": capabilities})
        return self.get_provider(provider_id)

    def get_provider(self, provider_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
        return self._provider_dict(row) if row else None

    @staticmethod
    def _provider_dict(row: sqlite3.Row) -> dict:
        data = dict(row)
        data["capabilities"] = json.loads(data["capabilities"])
        data["enabled"] = bool(data["enabled"])
        return data

    def discover_providers(self, capability: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM providers WHERE enabled=1").fetchall()
        matches = [self._provider_dict(row) for row in rows
                   if capability in json.loads(row["capabilities"])]
        return sorted(matches, key=lambda item: (item["name"], item["model"]))

    def create_task(self, prompt: str, *, capability: str, requester: str) -> dict:
        matches = self.discover_providers(capability)
        task_id = "task_" + uuid.uuid4().hex[:12]
        now = self._now()
        provider_id = matches[0]["id"] if matches else None
        status = "awaiting_approval" if provider_id else "needs_provider"
        with self._lock:
            self._conn.execute(
                "INSERT INTO tasks VALUES(?,?,?,?,?,?,NULL,NULL,?,?)",
                (task_id, prompt, capability, requester, provider_id, status, now, now),
            )
            self._audit(requester, "task.created", task_id,
                        {"capability": capability, "provider_id": provider_id})
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def approve_task(self, task_id: str, *, actor: str) -> dict:
        if actor != self.creator_id:
            raise PermissionDenied("Only the creator may approve execution")
        with self._lock:
            task = self.get_task(task_id)
            if not task:
                raise KeyError("Task not found")
            if not task["provider_id"]:
                raise ValueError("Cannot approve a task without a matching provider")
            self._conn.execute(
                "UPDATE tasks SET status='approved', approved_by=?, updated_at=? WHERE id=?",
                (actor, self._now(), task_id),
            )
            self._audit(actor, "task.approved", task_id, {"provider_id": task["provider_id"]})
        return {"task_id": task_id, "approved": True, "approved_by": actor}

    def authorize_execution(self, task_id: str, *, actor: str) -> dict:
        if actor != self.creator_id:
            raise PermissionDenied("Execution authorization is creator-only in this release")
        with self._lock:
            task = self.get_task(task_id)
            if not task:
                raise KeyError("Task not found")
            if task["status"] != "approved" or task["approved_by"] != self.creator_id:
                raise ApprovalRequired("Creator approval is required before execution")
            provider = self.get_provider(task["provider_id"])
            if not provider or not provider["enabled"]:
                raise ValueError("Selected provider is unavailable")
            if not os.getenv(provider["api_key_env"]):
                raise ValueError(f"Missing provider credential environment variable: {provider['api_key_env']}")
            self._conn.execute("UPDATE tasks SET status='executing', updated_at=? WHERE id=?",
                               (self._now(), task_id))
            self._audit(actor, "task.execution_started", task_id, {"provider_id": provider["id"]})
            return {"task_id": task_id, "provider_id": provider["id"],
                    "endpoint": provider["endpoint"], "model": provider["model"],
                    "api_key_env": provider["api_key_env"]}

    def set_policy(self, policy_id: str, *, allow_auto_execution: bool, actor: str) -> dict:
        if actor != self.creator_id:
            raise PermissionDenied("Only the creator may change policy")
        if allow_auto_execution:
            raise ValueError("Automatic execution is disabled in this release; explicit approval is required")
        with self._lock:
            self._conn.execute("UPDATE policies SET allow_auto_execution=? WHERE id=1",
                               (int(allow_auto_execution),))
            self._audit(actor, "policy.updated", policy_id,
                        {"allow_auto_execution": allow_auto_execution})
        return {"allow_auto_execution": allow_auto_execution}

    def save_memory(self, content: str, *, category: str = "general", actor: str | None = None) -> dict:
        memory_id = "mem_" + uuid.uuid4().hex[:12]
        with self._lock:
            self._conn.execute("INSERT INTO memories VALUES(?,?,?,?)",
                               (memory_id, content, category, self._now()))
            self._audit(actor or self.creator_id, "memory.saved", memory_id, {"category": category})
        return {"id": memory_id, "content": content, "category": category}

    def search_memory(self, query: str, limit: int = 10) -> list[dict]:
        terms = {term.lower() for term in re.findall(r"[\w-]{2,}", query)}
        with self._lock:
            rows = self._conn.execute("SELECT * FROM memories ORDER BY created_at DESC").fetchall()
        ranked = []
        for row in rows:
            data = dict(row)
            words = {term.lower() for term in re.findall(r"[\w-]{2,}", data["content"])}
            score = len(terms & words)
            if score:
                ranked.append((score, data))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in ranked[:max(1, min(limit, 100))]]

    def audit_events(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM audit ORDER BY created_at DESC LIMIT ?",
                                      (max(1, min(limit, 500)),)).fetchall()
        events = [dict(row) for row in rows]
        for event in events:
            event["details"] = json.loads(event["details"])
        return events

    def status(self) -> dict:
        with self._lock:
            providers = self._conn.execute("SELECT COUNT(*) FROM providers WHERE enabled=1").fetchone()[0]
            tasks = self._conn.execute("SELECT status, COUNT(*) AS count FROM tasks GROUP BY status").fetchall()
        return {"service": "BRILLA OMNIA", "status": "ready", "enabled_providers": providers,
                "tasks": {row["status"]: row["count"] for row in tasks},
                "approval_mode": "creator_required"}

    def record_execution(self, task_id: str, *, actor: str, result: dict | None = None,
                         error: str | None = None) -> dict:
        if actor != self.creator_id:
            raise PermissionDenied("Only the creator may record an execution result")
        status = "failed" if error else "succeeded"
        with self._lock:
            self._conn.execute(
                "UPDATE tasks SET status=?, result=?, updated_at=? WHERE id=?",
                (status, json.dumps(result, ensure_ascii=False) if result is not None else None,
                 self._now(), task_id),
            )
            self._audit(actor, "task." + status, task_id,
                        {"error": error[:500] if error else None})
        return self.get_task(task_id)
