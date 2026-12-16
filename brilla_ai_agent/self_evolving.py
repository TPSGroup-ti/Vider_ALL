"""Capability inventory and safe self-evolution planning primitives."""
from __future__ import annotations

from typing import Any
import uuid


def normalize_inventory(systems: list[dict[str, Any]]) -> dict[str, Any]:
    normalized = []
    capabilities: list[str] = []
    seen_systems: set[str] = set()
    for item in systems:
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        key = name.casefold()
        if key in seen_systems:
            continue
        seen_systems.add(key)
        raw = item.get("capabilities", [])
        if not isinstance(raw, list):
            raise ValueError("system capabilities must be a list")
        clean = []
        for capability in raw:
            value = str(capability).strip().lower()
            if value and value not in clean:
                clean.append(value)
                if value not in capabilities:
                    capabilities.append(value)
        normalized.append({"name": name, "capabilities": clean})
    return {"systems": normalized, "capabilities": capabilities, "system_count": len(normalized)}


def assess_capabilities(inventory: dict[str, Any], required: list[str]) -> dict[str, Any]:
    available = set(inventory.get("capabilities", []))
    requested = []
    for item in required:
        value = str(item).strip().lower()
        if value and value not in requested:
            requested.append(value)
    covered = [item for item in requested if item in available]
    missing = [item for item in requested if item not in available]
    coverage = round((len(covered) / len(requested)) * 100, 1) if requested else 100.0
    return {
        "system_count": int(inventory.get("system_count", 0)),
        "required": requested,
        "covered": covered,
        "missing": missing,
        "coverage_percent": coverage,
        "recommended_next": missing[0] if missing else None,
        "status": "gaps_found" if missing else "covered",
    }


def create_system_blueprint(name: str, description: str, required_capabilities: list[str]) -> dict[str, Any]:
    name = name.strip()
    description = description.strip()
    if not name or len(name) > 120:
        raise ValueError("system name must contain 1-120 characters")
    if not description or len(description) > 2000:
        raise ValueError("description must contain 1-2000 characters")
    if not isinstance(required_capabilities, list) or not required_capabilities:
        raise ValueError("at least one required capability is needed")
    capabilities = []
    for item in required_capabilities:
        value = str(item).strip().lower()
        if not value or value in capabilities:
            raise ValueError("capabilities must be non-empty and unique")
        capabilities.append(value)
    return {
        "proposal_id": "evo_" + uuid.uuid4().hex[:12],
        "name": name,
        "description": description,
        "required_capabilities": capabilities,
        "status": "proposed",
        "execution_policy": "human_approval_required",
        "deployment_policy": "never_automatic",
    }
