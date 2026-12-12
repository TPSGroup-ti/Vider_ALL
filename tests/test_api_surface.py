import os
import unittest

os.environ["OMNIA_API_KEY"] = "unit-test-api-secret"
os.environ["OMNIA_CREATOR_ID"] = "creator"
os.environ["OMNIA_DB_PATH"] = ":memory:"
os.environ["OMNIA_MCP_ALLOWED_HOSTS"] = "mcp.example.com"

from brilla_omnia.main import app


class OmniaAPISurfaceTests(unittest.TestCase):
    def test_rag_mcp_graph_evaluation_and_multi_agent_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        expected = {
            "/omnia/knowledge/documents/embed",
            "/omnia/knowledge/search",
            "/omnia/knowledge/graph",
            "/omnia/mcp/tools",
            "/omnia/mcp/calls/{call_id}/approve",
            "/omnia/evaluate",
            "/omnia/agents/requests",
            "/omnia/agents/requests/{run_id}/approve",
        }
        self.assertTrue(expected.issubset(paths))


if __name__ == "__main__":
    unittest.main()
