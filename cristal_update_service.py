"""Safe hardware/software inventory and update planning for Cristal.

This module observes only the host running the API. It never installs packages,
updates drivers, flashes firmware, or changes machine configuration.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import struct
import sys
import threading
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any


class CristalUpdateService:
    def __init__(self, chain_path: str | Path | None = None):
        self.chain_path = Path(chain_path or os.getenv(
            "CRISTAL_CHAIN_PATH", "cristal_chain/update_audit.jsonl"
        ))
        self._lock = threading.Lock()
        self._last_hardware: dict[str, Any] | None = None
        self._last_software: dict[str, Any] | None = None
        self._last_preparation: dict[str, Any] | None = None

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _append_chain(self, event: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            records = self.read_chain()
            previous_hash = records[-1]["record_hash"] if records else "GENESIS"
            record = {
                "timestamp": self._now(),
                "event": event,
                "payload": payload,
                "previous_hash": previous_hash,
            }
            canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            record["record_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            self.chain_path.parent.mkdir(parents=True, exist_ok=True)
            with self.chain_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return record

    def read_chain(self) -> list[dict[str, Any]]:
        if not self.chain_path.exists():
            return []
        records = []
        with self.chain_path.open("r", encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    records.append(json.loads(line))
        return records

    def check_hardware(self) -> dict[str, Any]:
        memory_bytes = None
        try:
            if hasattr(os, "sysconf"):
                memory_bytes = int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (ValueError, OSError, AttributeError):
            pass
        disk = shutil.disk_usage(str(Path.cwd()))
        result = {
            "checked_at": self._now(),
            "source": "current_api_host",
            "platform": platform.platform(),
            "system": platform.system(),
            "architecture": platform.machine(),
            "is_64_bit": struct.calcsize("P") * 8 == 64,
            "cpu": {"logical_cores": os.cpu_count()},
            "memory": {"total_bytes": memory_bytes, "available": memory_bytes is not None},
            "disk": {"path": str(Path.cwd()), "total_bytes": disk.total, "free_bytes": disk.free},
            "gpu": {"detected": False, "details": None, "note": "GPU inventory is not probed by this safe baseline."},
            "scope_note": "These are measurements of the API host, not every device in Sky Island.",
        }
        self._last_hardware = result
        self._append_chain("hardware_checked", result)
        return result

    def check_software(self) -> dict[str, Any]:
        packages = {}
        for package in ("fastapi", "uvicorn", "pydantic", "psutil", "torch", "transformers", "openai"):
            try:
                packages[package] = metadata.version(package)
            except metadata.PackageNotFoundError:
                packages[package] = None
        compatible = sys.version_info >= (3, 10) and struct.calcsize("P") * 8 == 64
        result = {
            "checked_at": self._now(),
            "source": "current_api_host",
            "python": platform.python_version(),
            "python_executable": sys.executable,
            "os": platform.platform(),
            "packages": packages,
            "ai_runtime_baseline": {
                "compatible": compatible,
                "status": "baseline_compatible" if compatible else "upgrade_or_review_required",
                "criteria": ["Python >= 3.10", "64-bit process"],
                "note": "This is a baseline check, not proof that a specific AI model or accelerator is compatible.",
            },
        }
        self._last_software = result
        self._append_chain("software_checked", result)
        return result

    def prepare(self, request: dict[str, Any]) -> dict[str, Any]:
        hardware = self._last_hardware or self.check_hardware()
        software = self._last_software or self.check_software()
        steps = [
            {"order": 1, "action": "backup", "description": "Create and verify a restorable system/data backup.", "risk": "low"},
            {"order": 2, "action": "compatibility_matrix", "description": "Confirm exact OS, CPU/GPU, driver, Python and AI framework requirements.", "risk": "low"},
            {"order": 3, "action": "staging", "description": "Test proposed software/driver versions in an isolated staging environment.", "risk": "medium"},
            {"order": 4, "action": "maintenance_window", "description": "Obtain owner approval and define rollback criteria before any change.", "risk": "medium"},
            {"order": 5, "action": "controlled_update", "description": "Apply only the explicitly approved updates, then run health and AI workload tests.", "risk": "high"},
        ]
        plan = {
            "plan_id": hashlib.sha256((self._now() + json.dumps(request, sort_keys=True)).encode()).hexdigest()[:16],
            "created_at": self._now(),
            "mode": "plan_only",
            "changes_applied": False,
            "target": request.get("target", "ai-compatible-runtime"),
            "hardware_snapshot_at": hardware["checked_at"],
            "software_snapshot_at": software["checked_at"],
            "compatibility": software["ai_runtime_baseline"],
            "steps": steps,
            "approval_required_before_changes": True,
            "scope": "current_api_host_only",
        }
        self._last_preparation = plan
        self._append_chain("update_plan_prepared", plan)
        return plan

    def status(self) -> dict[str, Any]:
        records = self.read_chain()
        return {
            "service": "Cristal Hardware & Software Update",
            "state": "ready",
            "last_hardware_check": self._last_hardware,
            "last_software_check": self._last_software,
            "last_preparation": self._last_preparation,
            "chain_records": len(records),
            "chain_path": str(self.chain_path),
            "chain_integrity": self.verify_chain(records),
        }

    @staticmethod
    def verify_chain(records: list[dict[str, Any]]) -> bool:
        previous = "GENESIS"
        for record in records:
            if record.get("previous_hash") != previous:
                return False
            supplied_hash = record.get("record_hash")
            body = {key: value for key, value in record.items() if key != "record_hash"}
            canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if supplied_hash != calculated:
                return False
            previous = supplied_hash
        return True
