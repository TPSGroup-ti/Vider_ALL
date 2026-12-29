"""Persistent Brilla runtime supervisor; no arbitrary prompt or shell execution."""
from __future__ import annotations
import json
import os
import signal
import socket
import sqlite3
import time
from datetime import datetime, timezone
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

    def run_forever(self, interval_seconds: int = 30, stop_event: Any = None) -> None:
        if interval_seconds < 5:
            raise ValueError("interval_seconds must be at least 5")
        while stop_event is None or not stop_event.is_set():
            self.record_heartbeat()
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
