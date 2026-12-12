from __future__ import annotations

import math
from typing import Any


class SelfImprovementEngine:
    """Evaluates proposed changes; never edits or deploys source code itself."""

    def evaluate_change(self, *, change_id: str, baseline_score: float,
                       candidate_score: float, tests_passed: bool,
                       human_approved: bool = False) -> dict[str, Any]:
        if not change_id.strip():
            raise ValueError("change_id is required")
        for value in (baseline_score, candidate_score):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Scores must be finite numbers")
        if not isinstance(tests_passed, bool) or not isinstance(human_approved, bool):
            raise ValueError("Approval and test status must be boolean")
        if not tests_passed:
            status, reason = "rejected", "Required tests did not pass."
        elif candidate_score <= baseline_score:
            status, reason = "rejected", "Candidate did not improve the measured score."
        elif not human_approved:
            status, reason = "awaiting_approval", "Tests passed; owner approval is still required."
        else:
            status, reason = "approved", "Tests passed and owner approval was supplied."
        return {"change_id": change_id, "baseline_score": baseline_score,
                "candidate_score": candidate_score, "tests_passed": tests_passed,
                "status": status, "reason": reason}
