"""Local Brilla coding worker: runs Aider only in a clean, non-protected Git worktree."""
from __future__ import annotations

import subprocess
from pathlib import Path


def validate_workspace(path: str) -> Path:
    """Require an existing Git repository root on a clean non-main branch."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("workspace must be an existing directory")

    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root, text=True, capture_output=True, check=False
        )
        if result.returncode:
            raise ValueError("workspace must be a Git repository root")
        return result.stdout.strip()

    git_root = Path(git("rev-parse", "--show-toplevel")).resolve()
    if git_root != root:
        raise ValueError("workspace must be the Git repository root")
    branch = git("branch", "--show-current")
    if branch in {"main", "master"}:
        raise ValueError("coding worker refuses to run on a protected branch")
    if git("status", "--porcelain"):
        raise ValueError("coding worker requires a clean working tree")
    return root


def build_aider_command(model: str, prompt: str) -> list[str]:
    model = model.strip()
    prompt = prompt.strip()
    if not model or not prompt:
        raise ValueError("model and prompt are required")
    return [
        "aider",
        "--model",
        f"ollama_chat/{model}",
        "--no-auto-commits",
        "--message",
        prompt,
    ]
