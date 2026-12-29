"""Integration tests proving Cristal is mounted inside the Brilla API."""
import os
import tempfile
import unittest

_TEMP = tempfile.TemporaryDirectory()
os.environ["AGENT_API_KEY"] = "test-brilla-key"
os.environ["AGENT_DB_PATH"] = os.path.join(_TEMP.name, "agent.db")
os.environ["CRISTAL_UPDATE_API_KEY"] = "test-cristal-owner-key"
os.environ["CRISTAL_CHAIN_PATH"] = os.path.join(_TEMP.name, "cristal-chain.jsonl")

from fastapi.testclient import TestClient
from brilla_ai_agent.main import app


class BrillaCristalIntegrationTests(unittest.TestCase):
    def test_cristal_health_is_available_under_brilla_api(self):
        with TestClient(app) as client:
            response = client.get("/cristal/update/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["service"], "cristal-update")

    def test_cristal_operational_routes_keep_owner_authentication(self):
        # Other test modules configure the same app module with their own test key.
        # Set the integration key immediately before the request to avoid import-order coupling.
        os.environ["CRISTAL_UPDATE_API_KEY"] = "test-cristal-owner-key"
        with TestClient(app) as client:
            denied = client.post("/cristal/update/check-hardware")
            self.assertEqual(denied.status_code, 401)
            allowed = client.post(
                "/cristal/update/check-hardware",
                headers={"X-Cristal-Owner-Key": "test-cristal-owner-key"},
            )
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(allowed.json()["source"], "current_api_host")


if __name__ == "__main__":
    unittest.main()
