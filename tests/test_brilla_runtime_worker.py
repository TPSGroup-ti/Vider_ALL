import sqlite3
import tempfile
import unittest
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
