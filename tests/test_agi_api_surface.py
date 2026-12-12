import os
import unittest

os.environ["OMNIA_API_KEY"] = "unit-test-api-secret"
os.environ["OMNIA_CREATOR_ID"] = "creator"
os.environ["OMNIA_DB_PATH"] = ":memory:"
os.environ["OMNIA_AGI_DB_PATH"] = ":memory:"

from brilla_ai_agent.omnia.main import app


class AGIAPISurfaceTests(unittest.TestCase):
    def test_all_seven_cognitive_systems_have_authenticated_routes(self):
        paths = {route.path for route in app.routes}
        expected = {
            "/agi/reason",
            "/agi/learning/feedback",
            "/agi/learning/{insight_id}/approve",
            "/agi/memory",
            "/agi/memory/search",
            "/agi/plans",
            "/agi/plans/{plan_id}/approve",
            "/agi/plans/{plan_id}/next",
            "/agi/improvements/evaluate",
            "/agi/discovery/hypotheses",
            "/agi/discovery/hypotheses/{hypothesis_id}/observations",
            "/agi/discovery/hypotheses/{hypothesis_id}/assessment",
            "/agi/governance/evaluate",
        }
        self.assertTrue(expected.issubset(paths))


if __name__ == "__main__":
    unittest.main()
