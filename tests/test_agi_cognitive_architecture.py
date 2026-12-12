import os
import tempfile
import unittest

from brilla_ai_agent.omnia.reasoning import GeneralReasoner
from brilla_ai_agent.omnia.learning import ContinuousLearner
from brilla_ai_agent.omnia.memory_engine import LongTermMemory
from brilla_ai_agent.omnia.planning import AutonomousPlanner, PlanValidationError
from brilla_ai_agent.omnia.self_improvement import SelfImprovementEngine
from brilla_ai_agent.omnia.scientific import ScientificDiscovery
from brilla_ai_agent.omnia.safety_governance import SafetyGovernance


class CognitiveArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "cognitive.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_reasoning_tracks_sources_and_unknowns_without_inventing_facts(self):
        result = GeneralReasoner().analyze(
            "Why did the service fail?",
            evidence=[{"source": "incident-1", "text": "Database connection timed out"}],
            constraints=["Do not infer an unobserved root cause"],
        )
        self.assertIn("incident-1", result["evidence_refs"])
        self.assertTrue(result["unknowns"])
        self.assertIn("hypotheses", result)

    def test_learning_requires_consent_and_human_approval(self):
        learner = ContinuousLearner(self.db, owner_id="owner")
        pending = learner.record_feedback(
            task_id="task-1", feedback="The summary omitted a source",
            rating=2, actor="owner", consent=True,
        )
        self.assertEqual(pending["status"], "pending_review")
        self.assertEqual(learner.approved_insights(), [])
        approved = learner.approve_insight(pending["id"], actor="owner")
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(len(learner.approved_insights()), 1)

    def test_learning_rejects_feedback_without_consent(self):
        learner = ContinuousLearner(self.db)
        with self.assertRaises(PermissionError):
            learner.record_feedback(
                task_id="task-1", feedback="private", rating=1,
                actor="owner", consent=False,
            )

    def test_long_term_memory_survives_restart_and_preserves_provenance(self):
        memory = LongTermMemory(self.db)
        item = memory.remember(
            "Brilla uses a bounded cognitive task graph",
            source="architecture-spec-v1", category="architecture",
            tags=["cognition", "planning"],
        )
        reopened = LongTermMemory(self.db)
        results = reopened.search("cognitive task graph")
        self.assertEqual(results[0]["id"], item["id"])
        self.assertEqual(results[0]["source"], "architecture-spec-v1")

    def test_planner_enforces_dag_and_approval_before_claim(self):
        planner = AutonomousPlanner(self.db, owner_id="owner")
        plan = planner.create_plan("Run a safe analysis", [
            {"id": "collect", "title": "Collect evidence", "depends_on": []},
            {"id": "analyze", "title": "Analyze evidence", "depends_on": ["collect"]},
        ], actor="owner")
        with self.assertRaises(PermissionError):
            planner.claim_next_step(plan["id"], actor="owner")
        planner.approve_plan(plan["id"], actor="owner")
        self.assertEqual(planner.claim_next_step(plan["id"], actor="owner")["step_id"], "collect")
        with self.assertRaises(PlanValidationError):
            planner.create_plan("Cycle", [
                {"id": "a", "title": "A", "depends_on": ["b"]},
                {"id": "b", "title": "B", "depends_on": ["a"]},
            ], actor="owner")

    def test_self_improvement_never_accepts_failed_tests_or_skips_approval(self):
        engine = SelfImprovementEngine()
        failed = engine.evaluate_change(
            change_id="patch-1", baseline_score=0.8, candidate_score=0.9,
            tests_passed=False, human_approved=True,
        )
        self.assertEqual(failed["status"], "rejected")
        pending = engine.evaluate_change(
            change_id="patch-2", baseline_score=0.8, candidate_score=0.9,
            tests_passed=True, human_approved=False,
        )
        self.assertEqual(pending["status"], "awaiting_approval")
        approved = engine.evaluate_change(
            change_id="patch-3", baseline_score=0.8, candidate_score=0.9,
            tests_passed=True, human_approved=True,
        )
        self.assertEqual(approved["status"], "approved")

    def test_scientific_discovery_reports_supported_and_refuted_hypotheses(self):
        discovery = ScientificDiscovery(self.db, owner_id="owner")
        hypothesis = discovery.register_hypothesis(
            "Caching reduces repeated database reads",
            rationale="Repeated requests may reuse cached values", actor="owner",
        )
        discovery.record_observation(
            hypothesis["id"], observation="Read count fell in controlled test",
            supports=True, source="experiment-1", actor="owner",
        )
        self.assertEqual(discovery.assess(hypothesis["id"])["status"], "supported")
        other = discovery.register_hypothesis("The cache is always correct",
                                               rationale="Untested claim", actor="owner")
        discovery.record_observation(
            other["id"], observation="A stale value was returned",
            supports=False, source="experiment-2", actor="owner",
        )
        self.assertEqual(discovery.assess(other["id"])["status"], "refuted")

    def test_governance_denies_prohibited_and_requires_approval_outside_sandbox(self):
        governance = SafetyGovernance(self.db, owner_id="owner")
        denied = governance.evaluate(
            action="bypass_authentication", environment="sandbox",
            risk="low", reversible=True, actor="owner",
        )
        self.assertEqual(denied["decision"], "deny")
        production = governance.evaluate(
            action="deploy", environment="production",
            risk="low", reversible=True, actor="owner",
        )
        self.assertEqual(production["decision"], "require_human")
        safe = governance.evaluate(
            action="run_local_tests", environment="sandbox",
            risk="low", reversible=True, actor="owner",
        )
        self.assertEqual(safe["decision"], "auto_approve")


if __name__ == "__main__":
    unittest.main()
