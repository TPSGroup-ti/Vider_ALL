from __future__ import annotations

import math
import threading
from datetime import datetime, timezone
from typing import Any


class GovernanceEngine:
    """Bounded autonomy policy: auto-approve only low-risk reversible local work."""

    BLOCKED_ACTIONS = {
        "disable_security",
        "bypass_authentication",
        "bypass_consent",
        "stealth_install",
        "unauthorized_access",
        "propagate_without_consent",
    }

    def __init__(
        self,
        *,
        monthly_budget: float,
        per_action_budget: float,
        allowed_environments: set[str] | None = None,
    ) -> None:
        if not self._valid_cost(monthly_budget) or not self._valid_cost(per_action_budget):
            raise ValueError("Budgets must be finite non-negative numbers")
        if per_action_budget > monthly_budget:
            raise ValueError("Per-action budget cannot exceed monthly budget")
        self.monthly_budget = float(monthly_budget)
        self.per_action_budget = float(per_action_budget)
        self.allowed_environments = set(allowed_environments or {"sandbox"})
        self._spent = 0.0
        self._lock = threading.RLock()
        self._audit: list[dict[str, Any]] = []

    @staticmethod
    def _valid_cost(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0

    def evaluate(self, request: dict[str, Any]) -> dict[str, Any]:
        action = str(request.get("action", "")).strip().lower()
        environment = str(request.get("environment", "")).strip().lower()
        risk = str(request.get("risk", "")).strip().lower()
        cost = request.get("estimated_cost")
        reversible = request.get("reversible") is True

        decision = "auto_approve"
        reason = "Low-risk reversible work is within the configured autonomy boundary."

        if not action or not environment or risk not in {"low", "medium", "high", "critical"}:
            decision, reason = "deny", "Required action, environment, or valid risk classification is missing."
        elif action in self.BLOCKED_ACTIONS:
            decision, reason = "deny", "This action violates a non-overridable safety boundary."
        elif not self._valid_cost(cost):
            decision, reason = "deny", "Estimated cost must be a finite non-negative number."
        elif environment == "production":
            decision, reason = "require_human", "Production changes require explicit human approval."
        elif request.get("external_system") is True:
            if request.get("owner_consent") is not True:
                decision, reason = "require_human", "The external system owner has not explicitly consented."
            else:
                decision, reason = "require_human", "External-system operations require scoped review before execution."
        elif environment not in self.allowed_environments:
            decision, reason = "require_human", "This environment is outside the pre-authorized autonomy scope."
        elif risk != "low" or not reversible:
            decision, reason = "require_human", "Only low-risk reversible work can be auto-approved."
        elif float(cost) > self.per_action_budget:
            decision, reason = "deny", "Estimated cost exceeds the per-action budget."
        else:
            with self._lock:
                if self._spent + float(cost) > self.monthly_budget:
                    decision, reason = "deny", "The configured monthly autonomy budget would be exceeded."
                else:
                    self._spent += float(cost)

        result = {
            "decision": decision,
            "reason": reason,
            "action": action,
            "environment": environment,
            "estimated_cost": cost,
            "budget_spent": self._spent,
            "budget_remaining": max(0.0, self.monthly_budget - self._spent),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self._audit.append(result.copy())
        return result

    def audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            return [event.copy() for event in self._audit[-max(1, min(limit, 500)):]]
