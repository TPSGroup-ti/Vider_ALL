import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient

os.environ["CRISTAL_UPDATE_API_KEY"] = "test-owner-key"

from cristal_update_api import app
from cristal_update_service import CristalUpdateService


class CristalUpdateServiceTests(unittest.TestCase):
    def test_hardware_inventory_is_labeled_as_host_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            service = CristalUpdateService(chain_path=Path(directory) / "chain.jsonl")
            result = service.check_hardware()
            self.assertEqual(result["source"], "current_api_host")
            self.assertIn("cpu", result)
            self.assertIn("memory", result)

    def test_prepare_creates_plan_without_installing_or_mutating_system(self):
        with tempfile.TemporaryDirectory() as directory:
            service = CristalUpdateService(chain_path=Path(directory) / "chain.jsonl")
            plan = service.prepare({"target": "ai-compatible-runtime"})
            self.assertEqual(plan["mode"], "plan_only")
            self.assertFalse(plan["changes_applied"])
            self.assertTrue(Path(directory, "chain.jsonl").exists())

    def test_chain_records_are_hash_linked(self):
        with tempfile.TemporaryDirectory() as directory:
            service = CristalUpdateService(chain_path=Path(directory) / "chain.jsonl")
            service.check_software()
            records = service.read_chain()
            self.assertGreaterEqual(len(records), 1)
            self.assertEqual(records[-1]["previous_hash"], records[-2]["record_hash"] if len(records) > 1 else "GENESIS")

    def test_api_requires_owner_key_for_inventory_and_prepare(self):
        client = TestClient(app)
        self.assertEqual(client.post("/update/check-hardware").status_code, 401)
        with patch.dict(os.environ, {"CRISTAL_UPDATE_API_KEY": "test-owner-key"}):
            response = client.post("/update/check-hardware", headers={"X-Cristal-Owner-Key": "test-owner-key"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "current_api_host")

    def test_required_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertTrue({
            "/update/health", "/update/check-hardware", "/update/check-software",
            "/update/prepare", "/update/status",
        }.issubset(paths))


if __name__ == "__main__":
    unittest.main()
