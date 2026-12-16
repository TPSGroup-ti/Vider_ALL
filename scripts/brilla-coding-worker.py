#!/usr/bin/env python3
"""Poll Brilla for approved coding jobs and execute them locally with Ollama + Aider.

Required environment:
  BRILLA_AGENT_URL       e.g. https://brilla.example.com
  BRILLA_AGENT_API_KEY   server-side AGENT_API_KEY
  BRILLA_WORKSPACE       absolute path to a clean Git worktree on a feature branch

Optional:
  BRILLA_CODE_MODEL      defaults to qwen2.5-coder:3b
  BRILLA_WORKER_POLL     polling interval in seconds (default 10)
  BRILLA_WORKER_TIMEOUT  per-task timeout in seconds (default 1800)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests

from brilla_ai_agent.coding_worker import build_aider_command, validate_workspace

MODEL = os.getenv("BRILLA_CODE_MODEL", "qwen2.5-coder:3b")
POLL_SECONDS = max(3, int(os.getenv("BRILLA_WORKER_POLL", "10")))
TASK_TIMEOUT = max(60, int(os.getenv("BRILLA_WORKER_TIMEOUT", "1800")))


def configuration() -> tuple[str, str, str]:
    base_url = os.getenv("BRILLA_AGENT_URL", "").strip().rstrip("/")
    api_key = os.getenv("BRILLA_AGENT_API_KEY", "").strip()
    workspace = os.getenv("BRILLA_WORKSPACE", "").strip()
    if not base_url.startswith("https://"):
        raise RuntimeError("BRILLA_AGENT_URL must be an HTTPS URL")
    if not api_key or not workspace:
        raise RuntimeError("Set BRILLA_AGENT_API_KEY and BRILLA_WORKSPACE")
    validate_workspace(workspace)
    return base_url, api_key, workspace


def request_headers(api_key: str) -> dict[str, str]:
    return {"X-API-Key": api_key, "Content-Type": "application/json"}


def execute_job(base_url: str, api_key: str, workspace: str, job: dict[str, Any]) -> None:
    job_id = str(job["job_id"])
    prompt = str(job["prompt"])
    result_status = "failed"
    result_text = ""
    error_text = ""
    try:
        validate_workspace(workspace)
        completed = subprocess.run(
            build_aider_command(MODEL, prompt),
            cwd=workspace,
            text=True,
            capture_output=True,
            timeout=TASK_TIMEOUT,
            check=False,
            env={**os.environ, "OLLAMA_API_BASE": "http://127.0.0.1:11434"},
        )
        result_text = (completed.stdout + "\n" + completed.stderr)[-12000:]
        if completed.returncode:
            error_text = f"Aider exited with code {completed.returncode}"
        else:
            result_status = "succeeded"
    except Exception as exc:
        error_text = str(exc)[:2000]

    response = requests.post(
        f"{base_url}/agent/coding/jobs/{job_id}/result",
        headers=request_headers(api_key),
        json={"status": result_status, "result": result_text, "error": error_text},
        timeout=30,
    )
    response.raise_for_status()


def main() -> None:
    base_url, api_key, workspace = configuration()
    headers = request_headers(api_key)
    print(f"Brilla local coding worker online; workspace={workspace}; model={MODEL}")
    while True:
        try:
            response = requests.get(
                f"{base_url}/agent/coding/jobs/next", headers=headers, timeout=30
            )
            response.raise_for_status()
            payload = response.json()
            job = payload.get("job")
            if job:
                print(f"Running Brilla coding job {job['job_id']}")
                execute_job(base_url, api_key, workspace, job)
            else:
                time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            print("Stopping Brilla local coding worker.")
            return
        except Exception as exc:
            print(f"Worker error: {exc}")
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
