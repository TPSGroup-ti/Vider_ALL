#!/usr/bin/env python3
"""Scan tracked Python source without importing or executing it, then report to Brilla."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(os.getenv("BRILLA_WORKSPACE", ".")).resolve()
BASE_URL = os.environ["BRILLA_AGENT_URL"].rstrip("/")
API_KEY = os.environ["BRILLA_AGENT_API_KEY"]


def main() -> int:
    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "*.py"],
        check=True, capture_output=True, text=True, timeout=20,
    ).stdout.splitlines()
    if len(tracked) > 5000:
        raise RuntimeError("Tracked Python file count exceeds 5000")
    files = {}
    total = 0
    for relative in tracked:
        path = (ROOT / relative).resolve()
        if ROOT not in path.parents or not path.is_file():
            continue
        raw = path.read_bytes()
        total += len(raw)
        if len(raw) > 2_000_000 or total > 20_000_000:
            raise RuntimeError("Repository scan size limit exceeded")
        files[relative] = raw.decode("utf-8", errors="replace")

    # Import the static parser from this repository; it never imports scanned modules.
    sys.path.insert(0, str(ROOT))
    from brilla_ai_agent.discovery import discover_repository

    report = discover_repository(files)
    response = requests.post(
        BASE_URL + "/agent/platform/discovery/report",
        json={"source": str(ROOT.name), **report},
        headers={"X-API-Key": API_KEY},
        timeout=45,
    )
    response.raise_for_status()
    print(response.json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
