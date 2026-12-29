"""MOTION external worker.

Polls Brilla for explicitly approved actions and invokes only the HTTPS tool
registered to the owning agent. It never executes shell commands or evaluates
user-provided code.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

import requests

API_URL = os.getenv("BRILLA_API_URL", "").rstrip("/")
API_KEY = os.getenv("AGENT_API_KEY", "")
POLL_SECONDS = max(1, int(os.getenv("MOTION_POLL_SECONDS", "5")))
REQUEST_TIMEOUT = max(1, int(os.getenv("MOTION_REQUEST_TIMEOUT", "20")))
MAX_RESULT_CHARS = 12000


def _headers(api_url: str) -> dict[str, str]:
    if not (api_url.startswith("https://") or api_url.startswith("http://brilla-coding-api:")):
        raise RuntimeError("BRILLA_API_URL must use HTTPS (or the private Docker Compose service URL)")
    if not API_KEY:
        raise RuntimeError("AGENT_API_KEY is required")
    return {"X-API-Key": API_KEY, "Content-Type": "application/json"}


def process_once(session: Any = requests) -> bool:
    """Claim and execute one approved action. Returns False when queue is idle."""
    api_url = os.getenv("BRILLA_API_URL", "").rstrip("/")
    headers = _headers(api_url)
    claim = session.get(
        api_url + "/agent/motion/actions/next",
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    claim.raise_for_status()
    action = claim.json().get("action")
    if not action:
        return False

    action_id = action["action_id"]
    tool_url = action.get("tool_url", "")
    if not tool_url.startswith("https://"):
        result_status, result_text, error_text = "failed", "", "Assigned tool URL must use HTTPS"
    else:
        payload = {
            "action_id": action_id,
            "agent_id": action["agent_id"],
            "agent_name": action["agent_name"],
            "agent_purpose": action["agent_purpose"],
            "goal": action["goal"],
            "proposal": action["proposal"],
        }
        try:
            response = session.post(
                tool_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )
            body = response.text[:MAX_RESULT_CHARS]
            response.raise_for_status()
            try:
                result = response.json()
            except ValueError:
                result = {"text": body}
            result_status, result_text, error_text = "succeeded", json.dumps(
                result, ensure_ascii=False, default=str
            )[:MAX_RESULT_CHARS], ""
        except Exception as exc:
            result_status, result_text, error_text = "failed", "", str(exc)[:2000]

    report = session.post(
        api_url + f"/agent/motion/actions/{action_id}/result",
        json={"status": result_status, "result": result_text, "error": error_text},
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    report.raise_for_status()
    return True


def run_forever() -> None:
    while True:
        try:
            worked = process_once()
            if not worked:
                time.sleep(POLL_SECONDS)
        except Exception:
            # Keep the worker alive; supervisor logs stderr and restarts on exit.
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run_forever()
