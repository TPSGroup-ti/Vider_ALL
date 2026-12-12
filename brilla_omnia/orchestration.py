from __future__ import annotations

import json
import os
import uuid

from brilla_omnia.core import PermissionDenied
from brilla_omnia.evaluation import evaluate_candidates


class MultiAgentOrchestrator:
    """Creator-approved fan-out to registered providers, followed by transparent ranking."""

    def __init__(self, core, connector):
        self.core = core
        self.connector = connector
        with core._lock:
            core._conn.executescript("""
            CREATE TABLE IF NOT EXISTS agent_runs (
              id TEXT PRIMARY KEY, prompt TEXT NOT NULL, capability TEXT NOT NULL,
              provider_ids TEXT NOT NULL, status TEXT NOT NULL, requested_by TEXT NOT NULL,
              approved_by TEXT, result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            """)
            core._conn.commit()

    def request(self, prompt: str, *, capability: str, actor: str,
                provider_ids: list[str] | None = None) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may request multi-agent execution")
        matches = self.core.discover_providers(capability)
        if provider_ids:
            wanted = set(provider_ids)
            matches = [provider for provider in matches if provider["id"] in wanted]
        if not matches:
            raise ValueError("No enabled provider matches this capability and selection")
        run_id = "run_" + uuid.uuid4().hex[:12]
        now = self.core._now()
        ids = [provider["id"] for provider in matches]
        with self.core._lock:
            self.core._conn.execute(
                "INSERT INTO agent_runs VALUES(?,?,?,?,? ,?,NULL,NULL,?,?)",
                (run_id, prompt, capability, json.dumps(ids), "awaiting_approval", actor, now, now),
            )
            self.core._audit(actor, "agents.run_requested", run_id,
                             {"provider_ids": ids, "capability": capability})
        return self.get_run(run_id)

    def get_run(self, run_id: str) -> dict | None:
        with self.core._lock:
            row = self.core._conn.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            return None
        result = dict(row)
        result["provider_ids"] = json.loads(result["provider_ids"])
        result["result"] = json.loads(result["result"]) if result["result"] else None
        return result

    def approve_and_run(self, run_id: str, *, actor: str) -> dict:
        if actor != self.core.creator_id:
            raise PermissionDenied("Only the creator may approve multi-agent execution")
        with self.core._lock:
            run = self.get_run(run_id)
            if not run:
                raise KeyError("Multi-agent run not found")
            if run["status"] != "awaiting_approval":
                raise ValueError("Multi-agent run is not awaiting approval")
            self.core._conn.execute(
                "UPDATE agent_runs SET status='executing', approved_by=?, updated_at=? WHERE id=?",
                (actor, self.core._now(), run_id),
            )
            self.core._audit(actor, "agents.run_approved", run_id,
                             {"provider_ids": run["provider_ids"]})

        candidates, errors = [], []
        for provider_id in run["provider_ids"]:
            provider = self.core.get_provider(provider_id)
            if not provider or not provider["enabled"]:
                errors.append({"provider_id": provider_id, "error": "Provider unavailable"})
                continue
            if not os.getenv(provider["api_key_env"]):
                errors.append({"provider_id": provider_id, "error": "Provider credential missing"})
                continue
            try:
                response = self.connector.complete(
                    endpoint=provider["endpoint"], model=provider["model"],
                    api_key_env=provider["api_key_env"], prompt=run["prompt"]
                )
                candidates.append({
                    "provider": provider["name"] + "/" + provider["model"],
                    "answer": response["answer"]
                })
            except Exception as exc:
                errors.append({"provider_id": provider_id, "error": str(exc)[:300]})

        ranked = evaluate_candidates(run["prompt"], candidates) if candidates else []
        final_result = {"ranked_candidates": ranked, "provider_errors": errors,
                        "successful_providers": len(candidates),
                        "requested_providers": len(run["provider_ids"])}
        status = "completed" if candidates else "failed"
        with self.core._lock:
            self.core._conn.execute(
                "UPDATE agent_runs SET status=?, result=?, updated_at=? WHERE id=?",
                (status, json.dumps(final_result, ensure_ascii=False), self.core._now(), run_id),
            )
            self.core._audit(actor, "agents.run_" + status, run_id,
                             {"successful_providers": len(candidates), "provider_errors": len(errors)})
        return self.get_run(run_id)
