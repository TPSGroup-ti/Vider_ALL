import os
import unittest

os.environ["OMNIA_API_KEY"] = "unit-test-api-secret"
os.environ["OMNIA_CREATOR_ID"] = "creator"
os.environ["OMNIA_DB_PATH"] = ":memory:"
os.environ["OMNIA_MCP_ALLOWED_HOSTS"] = "mcp.example.com"

from brilla_ai_agent.omnia.main import app


class OmniaAPISurfaceTests(unittest.TestCase):
    def test_rag_mcp_graph_evaluation_and_multi_agent_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        expected = {
            "/knowledge/documents/embed",
            "/knowledge/search",
            "/knowledge/graph",
            "/mcp/tools",
            "/mcp/calls/{call_id}/approve",
            "/evaluate",
            "/agents/requests",
            "/agents/requests/{run_id}/approve",
            "/cognition/plans",
            "/cognition/plans/{plan_id}/approve",
            "/cognition/plans/{plan_id}/next",
            "/cognition/plans/{plan_id}/steps/{step_id}/complete",
            "/federation/status",
            "/federation/peers",
            "/federation/heartbeat",
            "/federation/self/revoke",
            "/federation/state",
            "/federation/audit",
        }
        self.assertTrue(expected.issubset(paths))


if __name__ == "__main__":
    unittest.main()
