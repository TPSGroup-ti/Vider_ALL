"""Persistent Brilla runtime supervisor; no arbitrary prompt or shell execution."""
from __future__ import annotations
import json
import os
import signal
import socket
import sqlite3
import time
import ipaddress
import requests
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
from pathlib import Path
from typing import Any


class BrillaRuntimeWorker:
    def __init__(self, database_path: str | Path | None = None,
                 service_id: str = "brilla-runtime-worker", version: str = "1.0.0") -> None:
        self.database_path = Path(database_path or os.getenv("AGENT_DB_PATH", "data/agent.db"))
        self.service_id = service_id
        self.version = version

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def record_heartbeat(self) -> dict[str, Any]:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = self._now()
        details = {"hostname": socket.gethostname(), "pid": os.getpid(),
                   "database_path": str(self.database_path), "role": "supervisor"}
        with sqlite3.connect(self.database_path, timeout=10) as connection:
            connection.execute("PRAGMA busy_timeout=10000")
            connection.execute("""CREATE TABLE IF NOT EXISTS runtime_heartbeats (
                service_id TEXT PRIMARY KEY, status TEXT NOT NULL, version TEXT NOT NULL,
                details TEXT NOT NULL, last_seen TEXT NOT NULL)""")
            connection.execute("""INSERT INTO runtime_heartbeats
                (service_id,status,version,details,last_seen) VALUES (?,?,?,?,?)
                ON CONFLICT(service_id) DO UPDATE SET status=excluded.status,
                version=excluded.version,details=excluded.details,last_seen=excluded.last_seen""",
                (self.service_id, "online", self.version,
                 json.dumps(details, ensure_ascii=False), timestamp))
        return {"service_id": self.service_id, "status": "online",
                "version": self.version, "last_seen": timestamp, "details": details}

    @staticmethod
    def _validate_tool_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Approved tool URL must be HTTPS without embedded credentials")
        host = parsed.hostname.lower().rstrip(".")
        allowed = {item.strip().lower() for item in os.getenv("AGENT_ALLOWED_TOOL_HOSTS", "").split(",") if item.strip()}
        if not allowed:
            raise ValueError("AGENT_ALLOWED_TOOL_HOSTS allowlist must explicitly include at least one tool host")
        if host not in allowed:
            raise ValueError("Tool host is not in AGENT_ALLOWED_TOOL_HOSTS")
        try:
            addresses = {ipaddress.ip_address(host)}
        except ValueError:
            addresses = {
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            }
        if not addresses or any(not address.is_global for address in addresses):
            raise ValueError("Private and non-public tool addresses are not allowed")

    def process_next_task(self, request_sender: Any = None) -> dict[str, Any] | None:
        sender = request_sender or requests.post
        with sqlite3.connect(self.database_path, timeout=10) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA busy_timeout=10000")
            connection.execute("BEGIN IMMEDIATE")
            task = connection.execute(
                "SELECT * FROM tasks WHERE status='approved' ORDER BY created_at,id LIMIT 1"
            ).fetchone()
            if task is None:
                return None
            tool = connection.execute("SELECT * FROM tools WHERE id=?", (task["tool_id"],)).fetchone()
            connection.execute(
                "UPDATE tasks SET status='running',updated_at=? WHERE id=? AND status='approved'",
                (self._now(), task["id"]),
            )
        try:
            if tool is None:
                raise RuntimeError("Approved task has no registered tool")
            self._validate_tool_url(tool["url"])
            payload = json.loads(task["payload"] or "{}")
            response = sender(
                tool["url"], json=payload, timeout=30, allow_redirects=False,
                headers={"Content-Type": "application/json", "Idempotency-Key": task["id"]},
            )
            body = response.text[:1_000_000]
            if not response.ok:
                raise RuntimeError(f"Tool returned HTTP {response.status_code}: {body[:1000]}")
            try:
                result: Any = response.json()
            except ValueError:
                result = {"text": body}
            serialized = json.dumps(result, ensure_ascii=False, default=str)
            with sqlite3.connect(self.database_path, timeout=10) as connection:
                connection.execute(
                    "UPDATE tasks SET status='succeeded',result=?,error=NULL,updated_at=? WHERE id=?",
                    (serialized, self._now(), task["id"]),
                )
            return {"task_id": task["id"], "status": "succeeded", "result": result}
        except Exception as exc:
            with sqlite3.connect(self.database_path, timeout=10) as connection:
                connection.execute(
                    "UPDATE tasks SET status='failed',error=?,updated_at=? WHERE id=?",
                    (str(exc)[:2000], self._now(), task["id"]),
                )
            return {"task_id": task["id"], "status": "failed", "error": str(exc)[:500]}

    def recover_stale_tasks(self, lease_seconds: int = 300) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=lease_seconds)).isoformat()
        with sqlite3.connect(self.database_path, timeout=10) as connection:
            cursor = connection.execute(
                "UPDATE tasks SET status='approved',updated_at=? WHERE status='running' AND updated_at < ?",
                (self._now(), cutoff),
            )
            return cursor.rowcount

    def run_forever(self, interval_seconds: int = 30, stop_event: Any = None) -> None:
        if interval_seconds < 5:
            raise ValueError("interval_seconds must be at least 5")
        self.recover_stale_tasks()
        while stop_event is None or not stop_event.is_set():
            self.record_heartbeat()
            while self.process_next_task() is not None:
                if stop_event is not None and stop_event.is_set():
                    break
            if stop_event is None:
                time.sleep(interval_seconds)
            elif stop_event.wait(interval_seconds):
                break


def main() -> None:
    import threading
    stop_event = threading.Event()
    def stop(*_: Any) -> None:
        stop_event.set()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = int(os.getenv("BRILLA_RUNTIME_INTERVAL_SECONDS", "30"))
    BrillaRuntimeWorker().run_forever(interval_seconds=interval, stop_event=stop_event)


if __name__ == "__main__":
    main()
