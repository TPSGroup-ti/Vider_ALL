import unittest
from brilla_ai_agent.omnia.evaluation import evaluate_candidates


class EvaluationTests(unittest.TestCase):
    def test_ranks_candidates_using_explicit_rubric_signals(self):
        results = evaluate_candidates("Explain with evidence and citations",
            [{"provider":"a","answer":"Short."},
             {"provider":"b","answer":"Detailed explanation. Sources: https://example.com and https://docs.example.org"}])
        self.assertEqual(results[0]["provider"], "b")
        self.assertIn("signals", results[0])

    def test_rejects_empty_candidate_list(self):
        with self.assertRaises(ValueError):
            evaluate_candidates("prompt", [])


if __name__ == "__main__":
    unittest.main()
