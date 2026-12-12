import os
import tempfile
import unittest

from brilla_ai_agent.omnia.cognitive_runtime import CognitiveRuntime, PlanValidationError, PermissionDenied


class CognitiveRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runtime = CognitiveRuntime(os.path.join(self.temp.name, "cognition.db"), creator_id="creator")

    def tearDown(self):
        self.temp.cleanup()

    def plan(self):
        return self.runtime.create_plan("Prepare a research brief", [
            {"id": "collect", "title": "Collect sources", "depends_on": []},
            {"id": "analyze", "title": "Analyze evidence", "depends_on": ["collect"]},
            {"id": "write", "title": "Write brief", "depends_on": ["analyze"]},
        ], actor="creator")

    def test_plan_requires_creator_approval_before_steps_can_be_claimed(self):
        plan = self.plan()
        with self.assertRaises(PermissionDenied):
            self.runtime.claim_next_step(plan["id"], actor="creator")
        self.runtime.approve_plan(plan["id"], actor="creator")
        step = self.runtime.claim_next_step(plan["id"], actor="creator")
        self.assertEqual(step["id"], "collect")
        self.assertEqual(step["status"], "running")

    def test_dependencies_unlock_only_after_success(self):
        plan = self.plan()
        self.runtime.approve_plan(plan["id"], actor="creator")
        first = self.runtime.claim_next_step(plan["id"], actor="creator")
        self.runtime.complete_step(plan["id"], first["id"], actor="creator", result={"sources": 3})
        second = self.runtime.claim_next_step(plan["id"], actor="creator")
        self.assertEqual(second["id"], "analyze")

    def test_rejects_cycles_and_unknown_dependencies(self):
        with self.assertRaises(PlanValidationError):
            self.runtime.create_plan("cycle", [
                {"id": "a", "title": "A", "depends_on": ["b"]},
                {"id": "b", "title": "B", "depends_on": ["a"]},
            ], actor="creator")
        with self.assertRaises(PlanValidationError):
            self.runtime.create_plan("bad dependency", [
                {"id": "a", "title": "A", "depends_on": ["missing"]},
            ], actor="creator")

    def test_non_creator_cannot_approve_or_claim(self):
        plan = self.plan()
        with self.assertRaises(PermissionDenied):
            self.runtime.approve_plan(plan["id"], actor="not-creator")

    def test_plan_state_persists_after_reopening_database(self):
        plan = self.plan()
        db_path = os.path.join(self.temp.name, "cognition.db")
        reopened = CognitiveRuntime(db_path, creator_id="creator")
        self.assertEqual(reopened.get_plan(plan["id"])["goal"], "Prepare a research brief")


if __name__ == "__main__":
    unittest.main()
