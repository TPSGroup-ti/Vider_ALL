import unittest

from brilla_ai_agent.self_evolving import (
    assess_capabilities,
    create_system_blueprint,
    normalize_inventory,
)


class SelfEvolvingEngineTests(unittest.TestCase):
    def test_assessment_finds_missing_capabilities_and_ranks_gaps(self):
        inventory = normalize_inventory([
            {"name": "memory", "capabilities": ["store_memory", "search_memory"]}
        ])
        result = assess_capabilities(
            inventory,
            ["store_memory", "search_memory", "plan_workflows", "run_tests"],
        )
        self.assertEqual(result["covered"], ["store_memory", "search_memory"])
        self.assertEqual(result["missing"], ["plan_workflows", "run_tests"])
        self.assertEqual(result["coverage_percent"], 50.0)
        self.assertEqual(result["recommended_next"], "plan_workflows")

    def test_inventory_deduplicates_capabilities(self):
        inventory = normalize_inventory([
            {"name": "agent-a", "capabilities": ["run_tests", "run_tests"]},
            {"name": "agent-b", "capabilities": ["run_tests", "build_systems"]},
        ])
        self.assertEqual(inventory["capabilities"], ["run_tests", "build_systems"])

    def test_blueprint_is_proposal_not_executable_deployment(self):
        blueprint = create_system_blueprint(
            "Workflow Planner",
            "Plan multi-step work",
            ["plan_workflows", "prioritize_tasks"],
        )
        self.assertEqual(blueprint["status"], "proposed")
        self.assertEqual(blueprint["required_capabilities"], ["plan_workflows", "prioritize_tasks"])
        self.assertNotIn("deploy", blueprint)
        self.assertNotIn("execute", blueprint)

    def test_blueprint_rejects_blank_or_duplicate_capabilities(self):
        with self.assertRaises(ValueError):
            create_system_blueprint(" ", "description", ["build"])
        with self.assertRaises(ValueError):
            create_system_blueprint("Builder", "description", ["build", "build"])


if __name__ == "__main__":
    unittest.main()
