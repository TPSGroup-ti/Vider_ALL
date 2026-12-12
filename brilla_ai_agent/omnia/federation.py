from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse


class FederationPermissionError(PermissionError):
    pass


class FederationRegistry:
    """Opt-in AI peer registry. It never installs software or executes remote work."""

    def __init__(self, db_path: str, *, creator_id: str = "creator"):
        self.creator_id = creator_id
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript("""
        CREATE TABLE IF NOT EXISTS federation_nodes (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            capabilities TEXT NOT NULL,
            consent_version TEXT NOT NULL,
            token_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_seen_at TEXT
        );
        CREATE TABLE IF NOT EXISTS federation_settings (
            id INTEGER PRIMARY KEY CHECK(id=1),
            enabled INTEGER NOT NULL
        );
        INSERT OR IGNORE INTO federation_settings(id, enabled) VALUES(1, 1);
        CREATE TABLE IF NOT EXISTS federation_audit (
            id TEXT PRIMARY KEY,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            node_id TEXT,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        self._conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_endpoint(endpoint: str) -> str:
        parsed = urlparse(endpoint)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("Peer endpoint must be HTTPS without credentials, query, or fragment")
        if parsed.hostname.lower() in {"localhost", "localhost.localdomain"}:
            raise ValueError("Local peer endpoints are not allowed")
        return endpoint.rstrip("/")

    @staticmethod
    def _node(row: sqlite3.Row) -> dict:
        result = dict(row)
        result["capabilities"] = json.loads(result["capabilities"])
        result.pop("token_hash", None)
        return result

    def _audit(self, actor: str, action: str, node_id: str | None, details: dict) -> None:
        self._conn.execute(
            "INSERT INTO federation_audit VALUES(?,?,?,?,?,?)",
            ("evt_" + uuid.uuid4().hex, actor, action, node_id,
             json.dumps(details, ensure_ascii=False), self._now()),
        )

    def register(self, *, actor: str, name: str, endpoint: str,
                 capabilities: list[str], consent_version: str) -> dict:
        if not hmac.compare_digest(actor, self.creator_id):
            raise FederationPermissionError("Creator approval is required to register a peer")
        name = name.strip()
        consent_version = consent_version.strip()
        if not name or len(name) > 100:
            raise ValueError("Peer name must contain 1 to 100 characters")
        if not capabilities or len(capabilities) > 30:
            raise ValueError("Provide between 1 and 30 capabilities")
        clean_caps = sorted({str(item).strip().lower() for item in capabilities if str(item).strip()})
        if not clean_caps or any(len(item) > 80 for item in clean_caps):
            raise ValueError("Capabilities must contain 1 to 80 characters")
        if not consent_version or len(consent_version) > 40:
            raise ValueError("An explicit consent version is required")
        clean_endpoint = self._validate_endpoint(endpoint)
        node_id = "peer_" + uuid.uuid4().hex[:12]
        token = secrets.token_urlsafe(32)
        now = self._now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO federation_nodes VALUES(?,?,?,?,?,?,?,?,NULL)",
                (node_id, name, clean_endpoint, json.dumps(clean_caps),
                 consent_version, hashlib.sha256(token.encode()).hexdigest(), "active", now),
            )
            self._audit(actor, "peer.registered", node_id,
                        {"name": name, "capabilities": clean_caps, "consent_version": consent_version})
            self._conn.commit()
        return {"node": self.get_node(node_id), "token": token}

    def get_node(self, node_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM federation_nodes WHERE id=?", (node_id,)).fetchone()
            return self._node(row) if row else None

    def authenticate_node(self, token: str) -> dict:
        if not token or len(token) > 256:
            raise FederationPermissionError("Invalid peer token")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM federation_nodes WHERE token_hash=? AND status='active'",
                (token_hash,),
            ).fetchone()
            if not row:
                raise FederationPermissionError("Peer token is invalid or revoked")
            return self._node(row)

    def heartbeat(self, token: str) -> dict:
        node = self.authenticate_node(token)
        now = self._now()
        with self._lock:
            self._conn.execute("UPDATE federation_nodes SET last_seen_at=? WHERE id=?",
                               (now, node["id"]))
            self._audit(node["id"], "peer.heartbeat", node["id"], {})
            self._conn.commit()
        return self.get_node(node["id"])

    def revoke(self, *, actor: str, node_id: str) -> dict:
        with self._lock:
            row = self._conn.execute("SELECT * FROM federation_nodes WHERE id=?", (node_id,)).fetchone()
            if not row:
                raise KeyError("Peer not found")
            if not hmac.compare_digest(actor, self.creator_id) and not hmac.compare_digest(actor, node_id):
                raise FederationPermissionError("Only the creator or the peer itself may revoke this peer")
            self._conn.execute("UPDATE federation_nodes SET status='revoked' WHERE id=?", (node_id,))
            self._audit(actor, "peer.revoked", node_id, {})
            self._conn.commit()
        return self.get_node(node_id)

    def set_enabled(self, *, actor: str, enabled: bool) -> dict:
        if not hmac.compare_digest(actor, self.creator_id):
            raise FederationPermissionError("Only the creator may change federation state")
        with self._lock:
            self._conn.execute("UPDATE federation_settings SET enabled=? WHERE id=1", (int(enabled),))
            self._audit(actor, "federation.enabled" if enabled else "federation.paused", None, {})
            self._conn.commit()
        return self.status()

    def discover(self, capability: str | None = None) -> list[dict]:
        with self._lock:
            enabled = self._conn.execute("SELECT enabled FROM federation_settings WHERE id=1").fetchone()[0]
            if not enabled:
                return []
            rows = self._conn.execute(
                "SELECT * FROM federation_nodes WHERE status='active' ORDER BY name"
            ).fetchall()
        peers = [self._node(row) for row in rows]
        if capability:
            peers = [peer for peer in peers if capability.lower() in peer["capabilities"]]
        return peers

    def status(self) -> dict:
        with self._lock:
            enabled = bool(self._conn.execute(
                "SELECT enabled FROM federation_settings WHERE id=1"
            ).fetchone()[0])
            counts = self._conn.execute(
                "SELECT status, COUNT(*) AS count FROM federation_nodes GROUP BY status"
            ).fetchall()
        return {"enabled": enabled, "nodes": {row["status"]: row["count"] for row in counts},
                "execution_mode": "manual_approval_only", "remote_execution_enabled": False}

    def audit_events(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM federation_audit ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        events = [dict(row) for row in rows]
        for event in events:
            event["details"] = json.loads(event["details"])
        return events
