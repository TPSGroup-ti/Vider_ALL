import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from brilla_ai_agent.coding_worker import build_aider_command, validate_workspace


class CodingWorkerPolicyTests(unittest.TestCase):
    def make_git_workspace(self, branch="feature/coding-agent"):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        subprocess.run(["git", "init", "-b", branch], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
        (root / "README.md").write_text("test\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-m", "initial"], cwd=root, check=True, capture_output=True)
        return temp, root

    def test_workspace_requires_a_git_repository_on_non_protected_branch(self):
        temp, root = self.make_git_workspace()
        self.addCleanup(temp.cleanup)
        self.assertEqual(validate_workspace(str(root)), root.resolve())

    def test_workspace_rejects_main_branch(self):
        temp, root = self.make_git_workspace(branch="main")
        self.addCleanup(temp.cleanup)
        with self.assertRaisesRegex(ValueError, "protected branch"):
            validate_workspace(str(root))

    def test_workspace_rejects_uncommitted_changes(self):
        temp, root = self.make_git_workspace()
        self.addCleanup(temp.cleanup)
        (root / "README.md").write_text("dirty\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clean working tree"):
            validate_workspace(str(root))

    def test_aider_command_uses_argument_list_and_disables_auto_commits(self):
        command = build_aider_command("qwen2.5-coder:3b", "Add a unit test")
        self.assertEqual(command[:3], ["aider", "--model", "ollama_chat/qwen2.5-coder:3b"])
        self.assertIn("--no-auto-commits", command)
        self.assertIn("--message", command)
        self.assertEqual(command[-1], "Add a unit test")


if __name__ == "__main__":
    unittest.main()
