import os
import unittest
from brilla_ai_agent.omnia.core import OmniaCore, PermissionDenied
from brilla_ai_agent.omnia.orchestration import MultiAgentOrchestrator


class FakeConnector:
    def __init__(self):
        self.calls = []

    def complete(self, *, endpoint, model, api_key_env, prompt):
        self.calls.append((model, prompt))
        return {"answer": f"Detailed response about {prompt}. Evidence: https://example.com/{model}"}


class MultiAgentOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.core = OmniaCore(db_path=":memory:", creator_id="creator")
        os.environ["AGENT_A_KEY"] = "secret-a"
        os.environ["AGENT_B_KEY"] = "secret-b"
        os.environ["OMNIA_ALLOWED_HOSTS"] = "a.example.com,b.example.com"
        self.core.register_provider(name="agent-a", model="model-a", endpoint="https://a.example.com/v1",
                                    api_key_env="AGENT_A_KEY", capabilities=["research"])
        self.core.register_provider(name="agent-b", model="model-b", endpoint="https://b.example.com/v1",
                                    api_key_env="AGENT_B_KEY", capabilities=["research"])
        self.connector = FakeConnector()
        self.orchestrator = MultiAgentOrchestrator(self.core, self.connector)

    def test_run_requires_creator_approval_then_queries_each_provider(self):
        request = self.orchestrator.request("research AI safety", capability="research", actor="creator")
        self.assertEqual(request["status"], "awaiting_approval")
        self.assertEqual(len(self.connector.calls), 0)
        result = self.orchestrator.approve_and_run(request["id"], actor="creator")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["result"]["ranked_candidates"]), 2)
        self.assertEqual(len(self.connector.calls), 2)

    def test_non_creator_cannot_request_or_approve_multi_agent_run(self):
        with self.assertRaises(PermissionDenied):
            self.orchestrator.request("research", capability="research", actor="agent")
        request = self.orchestrator.request("research", capability="research", actor="creator")
        with self.assertRaises(PermissionDenied):
            self.orchestrator.approve_and_run(request["id"], actor="agent")


if __name__ == "__main__":
    unittest.main()
