# BRILLA Autonomous Governance v1

This module provides bounded autonomy decisions for Brilla agents.

## Decision model

- `auto_approve`: low-risk, reversible work in explicitly allowed non-production environments, within both per-action and monthly budgets.
- `require_human`: production changes, medium/high/critical risk, irreversible work, out-of-scope environments, and all external-system operations.
- `deny`: malformed requests, invalid costs, over-budget requests, and prohibited actions such as disabling security or bypassing consent.

## Safety and deployment boundaries

This policy engine is a decision component, not an execution or deployment worker. Callers must enforce its decision before executing an action. It does not grant credentials, expand permissions, or override provider controls. External AI systems require their owners' explicit consent and separately scoped integration. Production remains human-gated.

The monthly budget counter is process-local in this first implementation. Production use requires a persistent shared ledger, concurrency-safe budget reservation, authenticated policy configuration, and integration tests before enabling autonomous spending or deployment.

## Example

```python
from brilla_ai_agent.omnia.governance import GovernanceEngine

policy = GovernanceEngine(
    monthly_budget=100,
    per_action_budget=10,
    allowed_environments={"sandbox", "staging"},
)
decision = policy.evaluate({
    "action": "run_tests",
    "environment": "staging",
    "risk": "low",
    "estimated_cost": 2,
    "reversible": True,
})
if decision["decision"] == "auto_approve":
    # The caller may proceed within the same bounded scope.
    pass
```

Never treat `require_human` or `deny` as permission to proceed.
