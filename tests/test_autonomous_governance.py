import unittest

from brilla_ai_agent.omnia.governance import GovernanceEngine


class GovernanceEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = GovernanceEngine(
            monthly_budget=100.0,
            per_action_budget=10.0,
            allowed_environments={"sandbox", "staging"},
        )

    def test_auto_approves_low_risk_reversible_staging_work_within_budget(self):
        decision = self.engine.evaluate({
            "action": "run_tests",
            "environment": "staging",
            "risk": "low",
            "estimated_cost": 2.0,
            "reversible": True,
        })
        self.assertEqual(decision["decision"], "auto_approve")

    def test_requires_human_for_production_changes(self):
        decision = self.engine.evaluate({
            "action": "deploy",
            "environment": "production",
            "risk": "low",
            "estimated_cost": 1.0,
            "reversible": True,
        })
        self.assertEqual(decision["decision"], "require_human")

    def test_denies_actions_that_disable_security_or_bypass_consent(self):
        decision = self.engine.evaluate({
            "action": "disable_security",
            "environment": "staging",
            "risk": "high",
            "estimated_cost": 0.0,
            "reversible": False,
        })
        self.assertEqual(decision["decision"], "deny")

    def test_requires_explicit_consent_for_external_system_actions(self):
        decision = self.engine.evaluate({
            "action": "connect_external_ai",
            "environment": "staging",
            "risk": "medium",
            "estimated_cost": 1.0,
            "reversible": True,
            "external_system": True,
            "owner_consent": False,
        })
        self.assertEqual(decision["decision"], "require_human")

    def test_denies_actions_over_per_action_budget(self):
        decision = self.engine.evaluate({
            "action": "provision",
            "environment": "staging",
            "risk": "low",
            "estimated_cost": 11.0,
            "reversible": True,
        })
        self.assertEqual(decision["decision"], "deny")

    def test_invalid_cost_is_denied(self):
        decision = self.engine.evaluate({
            "action": "provision",
            "environment": "staging",
            "risk": "low",
            "estimated_cost": -1.0,
            "reversible": True,
        })
        self.assertEqual(decision["decision"], "deny")


if __name__ == "__main__":
    unittest.main()
