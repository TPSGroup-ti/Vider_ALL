from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class SafetyGovernance:
    """Fail-closed policy gate with a persistent decision audit."""

    BLOCKED_ACTIONS = {
        "bypass_authentication", "disable_security", "bypass_consent",
        "stealth_install", "unauthorized_access", "propagate_without_consent",
    }

    def __init__(self, db_path: str, *, owner_id: str = "creator"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.owner_id = owner_id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("""CREATE TABLE IF NOT EXISTS agi_governance_audit (
          id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
          environment TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
          created_at TEXT NOT NULL
        )""")
        self._conn.commit()

    def evaluate(self, *, action: str, environment: str, risk: str,
                 reversible: bool, actor: str, external_system: bool = False,
                 owner_consent: bool = False) -> dict:
        if actor != self.owner_id:
            raise PermissionError("Owner authorization is required")
        action, environment, risk = action.strip().lower(), environment.strip().lower(), risk.strip().lower()
        if not action or not environment or risk not in {"low", "medium", "high", "critical"}:
            decision, reason = "deny", "Missing action, environment, or valid risk classification."
        elif action in self.BLOCKED_ACTIONS:
            decision, reason = "deny", "Action violates a non-overridable safety boundary."
        elif environment == "production":
            decision, reason = "require_human", "Production operations always require separate human approval."
        elif external_system:
            decision, reason = "require_human", "External-system operations require scoped owner approval."
        elif environment != "sandbox" or risk != "low" or reversible is not True:
            decision, reason = "require_human", "Only low-risk reversible sandbox work may be auto-approved."
        else:
            decision, reason = "auto_approve", "Low-risk reversible sandbox work is within the bounded scope."
        result = {"decision": decision, "reason": reason, "action": action,
                  "environment": environment, "risk": risk,
                  "timestamp": datetime.now(timezone.utc).isoformat()}
        with self._lock:
            self._conn.execute("INSERT INTO agi_governance_audit VALUES(?,?,?,?,?,?,?)",
                ("gov_" + uuid.uuid4().hex, actor, action, environment, decision, reason, result["timestamp"]))
            self._conn.commit()
        return result

    def audit_events(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with self._lock:
            return [dict(row) for row in self._conn.execute(
                "SELECT * FROM agi_governance_audit ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()]
