import unittest
import os
from brilla_ai_agent.omnia.core import OmniaCore, ApprovalRequired, PermissionDenied


class OmniaCoreTests(unittest.TestCase):
    def setUp(self):
        self.core = OmniaCore(db_path=":memory:", creator_id="creator")
        os.environ["TEST_AI_KEY"] = "unit-test-secret"
        os.environ["OMNIA_ALLOWED_HOSTS"] = "ai.example.com"

    def test_provider_registration_and_capability_discovery(self):
        provider = self.core.register_provider(
            name="local-test", model="test-model", endpoint="https://ai.example.com/v1",
            api_key_env="TEST_AI_KEY", capabilities=["text", "summarize"]
        )
        matches = self.core.discover_providers("summarize")
        self.assertEqual(matches[0]["id"], provider["id"])

    def test_task_requires_creator_approval_before_execution(self):
        provider = self.core.register_provider(
            name="local-test", model="test-model", endpoint="https://ai.example.com/v1",
            api_key_env="TEST_AI_KEY", capabilities=["text"]
        )
        task = self.core.create_task("hello", capability="text", requester="creator")
        with self.assertRaises(ApprovalRequired):
            self.core.authorize_execution(task["id"], actor="creator")
        approval = self.core.approve_task(task["id"], actor="creator")
        self.assertTrue(approval["approved"])
        self.assertEqual(self.core.authorize_execution(task["id"], actor="creator")["provider_id"], provider["id"])

    def test_non_creator_cannot_approve_or_change_policy(self):
        task = self.core.create_task("hello", capability="text", requester="agent")
        with self.assertRaises(PermissionDenied):
            self.core.approve_task(task["id"], actor="agent")
        with self.assertRaises(PermissionDenied):
            self.core.set_policy("agent", allow_auto_execution=True, actor="agent")

    def test_memory_search_returns_relevant_entries(self):
        self.core.save_memory("The deployment uses Railway and SQLite", category="ops")
        self.core.save_memory("The product uses a React frontend", category="product")
        found = self.core.search_memory("Railway SQLite")
        self.assertEqual(len(found), 1)
        self.assertIn("Railway", found[0]["content"])

    def test_audit_records_approval(self):
        self.core.register_provider(name="local-test", model="test-model",
            endpoint="https://ai.example.com/v1", api_key_env="TEST_AI_KEY", capabilities=["text"])
        task = self.core.create_task("hello", capability="text", requester="creator")
        self.core.approve_task(task["id"], actor="creator")
        events = self.core.audit_events()
        self.assertTrue(any(event["action"] == "task.approved" for event in events))

    def test_creator_cannot_enable_automatic_execution_in_this_release(self):
        with self.assertRaises(ValueError):
            self.core.set_policy("global", allow_auto_execution=True, actor="creator")

    def test_provider_registration_rejects_plain_http(self):
        with self.assertRaises(ValueError):
            self.core.register_provider(name="bad", model="m", endpoint="http://ai.example.com/v1",
                api_key_env="TEST_AI_KEY", capabilities=["text"])

    def test_provider_registration_is_creator_only(self):
        with self.assertRaises(PermissionDenied):
            self.core.register_provider(name="bad", model="m", endpoint="https://ai.example.com/v1",
                api_key_env="TEST_AI_KEY", capabilities=["text"], actor="agent")

    def test_missing_provider_creates_unroutable_task(self):
        task = self.core.create_task("hello", capability="vision", requester="creator")
        self.assertEqual(task["status"], "needs_provider")
        with self.assertRaises(ValueError):
            self.core.approve_task(task["id"], actor="creator")


if __name__ == "__main__":
    unittest.main()
