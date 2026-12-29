import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

from brilla_runtime_worker import BrillaRuntimeWorker


class BrillaRuntimeWorkerTests(unittest.TestCase):
    def test_heartbeat_is_persisted_and_survives_worker_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "agent.db"
            worker = BrillaRuntimeWorker(database_path=database, service_id="brilla-runtime")

            worker.record_heartbeat()

            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT service_id,status,version FROM runtime_heartbeats WHERE service_id=?",
                    ("brilla-runtime",),
                ).fetchone()

            self.assertEqual(row, ("brilla-runtime", "online", "1.0.0"))

            restarted_worker = BrillaRuntimeWorker(database_path=database, service_id="brilla-runtime")
            restarted_worker.record_heartbeat()
            with sqlite3.connect(database) as connection:
                count = connection.execute("SELECT COUNT(*) FROM runtime_heartbeats").fetchone()[0]
            self.assertEqual(count, 1)

    def test_worker_executes_only_owner_approved_tool_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "agent.db"
            with sqlite3.connect(database) as connection:
                connection.executescript("""
                    CREATE TABLE tools (id TEXT PRIMARY KEY, name TEXT, url TEXT,
                        description TEXT, created_at TEXT);
                    CREATE TABLE tasks (id TEXT PRIMARY KEY, prompt TEXT, tool_id TEXT,
                        status TEXT, payload TEXT, result TEXT, error TEXT,
                        created_at TEXT, updated_at TEXT);
                    INSERT INTO tools VALUES ('tool-1','safe-tool','https://example.com/run','','now');
                    INSERT INTO tasks VALUES ('task-pending','not approved','tool-1','planned','{}',NULL,NULL,'now','now');
                    INSERT INTO tasks VALUES ('task-approved','approved','tool-1','approved','{"value":7}',NULL,NULL,'now','now');
                """)

            response = Mock()
            response.ok = True
            response.status_code = 200
            response.text = '{"accepted":true}'
            response.json.return_value = {"accepted": True}
            sender = Mock(return_value=response)
            worker = BrillaRuntimeWorker(database_path=database)

            with patch.dict("os.environ", {"AGENT_ALLOWED_TOOL_HOSTS": "example.com"}):
                with patch("brilla_runtime_worker.socket.getaddrinfo", return_value=[(None, None, None, None, ("93.184.216.34", 443))]):
                    result = worker.process_next_task(request_sender=sender)

            self.assertEqual(result["task_id"], "task-approved")
            self.assertEqual(result["status"], "succeeded")
            sender.assert_called_once()
            with sqlite3.connect(database) as connection:
                statuses = dict(connection.execute("SELECT id,status FROM tasks").fetchall())
            self.assertEqual(statuses["task-approved"], "succeeded")
            self.assertEqual(statuses["task-pending"], "planned")

    def test_worker_rejects_tool_execution_without_explicit_host_allowlist(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "agent.db"
            with sqlite3.connect(database) as connection:
                connection.executescript("""
                    CREATE TABLE tools (id TEXT PRIMARY KEY, name TEXT, url TEXT,
                        description TEXT, created_at TEXT);
                    CREATE TABLE tasks (id TEXT PRIMARY KEY, prompt TEXT, tool_id TEXT,
                        status TEXT, payload TEXT, result TEXT, error TEXT,
                        created_at TEXT, updated_at TEXT);
                    INSERT INTO tools VALUES ('tool-1','safe-tool','https://example.com/run','','now');
                    INSERT INTO tasks VALUES ('task-approved','approved','tool-1','approved','{}',NULL,NULL,'now','now');
                """)
            sender = Mock()
            worker = BrillaRuntimeWorker(database_path=database)
            with patch.dict("os.environ", {"AGENT_ALLOWED_TOOL_HOSTS": ""}):
                result = worker.process_next_task(request_sender=sender)
            self.assertEqual(result["status"], "failed")
            self.assertIn("allowlist", result["error"].lower())
            sender.assert_not_called()

    def test_worker_heartbeat_records_component_details(self):
        with tempfile.TemporaryDirectory() as directory:
            worker = BrillaRuntimeWorker(
                database_path=Path(directory) / "agent.db",
                service_id="brilla-runtime",
            )

            result = worker.record_heartbeat()

            self.assertEqual(result["service_id"], "brilla-runtime")
            self.assertEqual(result["status"], "online")
            self.assertIn("pid", result["details"])
            self.assertIn("hostname", result["details"])


if __name__ == "__main__":
    unittest.main()
