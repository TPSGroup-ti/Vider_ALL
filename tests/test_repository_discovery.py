import unittest
from brilla_ai_agent.discovery import discover_repository


class RepositoryDiscoveryTests(unittest.TestCase):
    def test_discovers_python_modules_and_fastapi_routes_without_importing_code(self):
        files = {
            "brilla_ai_agent/main.py": "from fastapi import FastAPI\napp=FastAPI()\n@app.get('/health')\ndef health(): pass\n",
            "brilla_ai_agent/self_evolving.py": "def assess(): pass\n",
            "README.md": "# Brilla",
        }
        result = discover_repository(files)
        self.assertIn("brilla_ai_agent", [item["name"] for item in result["systems"]])
        self.assertIn("/health", result["api_routes"])
        self.assertGreaterEqual(result["summary"]["python_files"], 2)

    def test_ignores_non_python_and_limits_input_size(self):
        result = discover_repository({"docs/readme.md": "hello"})
        self.assertEqual(result["summary"]["python_files"], 0)
        with self.assertRaises(ValueError):
            discover_repository({"x.py": "a" * 2000001})


if __name__ == "__main__":
    unittest.main()
