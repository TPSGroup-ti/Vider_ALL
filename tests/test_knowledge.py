import unittest
from brilla_ai_agent.omnia.core import OmniaCore
from brilla_ai_agent.omnia.knowledge import KnowledgeStore


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.core = OmniaCore(db_path=":memory:", creator_id="creator")
        self.knowledge = KnowledgeStore(self.core)

    def test_document_is_searchable_by_keyword_and_vector(self):
        doc = self.knowledge.add_document(
            title="Deployment guide", text="Deploy Brilla with Railway and persistent SQLite storage.",
            source="project-doc", embedding=[1.0, 0.0, 0.0], actor="creator"
        )
        self.assertTrue(doc["id"].startswith("doc_"))
        found = self.knowledge.search("Brilla deployment", embedding=[0.9, 0.1, 0.0])
        self.assertEqual(found[0]["title"], "Deployment guide")
        self.assertGreater(found[0]["score"], 0)

    def test_vector_dimension_mismatch_is_rejected(self):
        self.knowledge.add_document(title="A", text="vector test", embedding=[1.0, 0.0], actor="creator")
        with self.assertRaises(ValueError):
            self.knowledge.search("vector", embedding=[1.0, 0.0, 0.0])

    def test_knowledge_graph_preserves_relationship(self):
        self.knowledge.add_relation("Brilla", "integrates", "OpenAI", actor="creator")
        graph = self.knowledge.graph("Brilla")
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["edges"][0]["relation"], "integrates")


if __name__ == "__main__":
    unittest.main()
