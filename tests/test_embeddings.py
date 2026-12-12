import os
import unittest
from unittest.mock import Mock, patch
from brilla_ai_agent.omnia.connectors.openai_compatible import OpenAICompatibleConnector


class EmbeddingConnectorTests(unittest.TestCase):
    def setUp(self):
        os.environ["TEST_EMBEDDING_KEY"] = "test-secret"

    @patch("brilla_ai_agent.omnia.connectors.openai_compatible.requests.post")
    def test_returns_embedding_vector_from_provider(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"data": [{"embedding": [0.1, 0.2, 0.3]}], "model": "embed-test"}
        post.return_value = response
        result = OpenAICompatibleConnector().embed(
            endpoint="https://api.example.com/v1", model="embed-test",
            api_key_env="TEST_EMBEDDING_KEY", text="Brilla memory"
        )
        self.assertEqual(result["embedding"], [0.1, 0.2, 0.3])
        self.assertEqual(post.call_args.kwargs["json"]["input"], "Brilla memory")

    def test_missing_embedding_credential_is_rejected(self):
        os.environ.pop("MISSING_EMBEDDING_KEY", None)
        with self.assertRaises(RuntimeError):
            OpenAICompatibleConnector().embed(
                endpoint="https://api.example.com/v1", model="embed-test",
                api_key_env="MISSING_EMBEDDING_KEY", text="hello"
            )


if __name__ == "__main__":
    unittest.main()
