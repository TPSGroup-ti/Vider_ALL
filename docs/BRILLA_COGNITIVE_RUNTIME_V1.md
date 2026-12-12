# BRILLA Cognitive Runtime v1

This increment adds a persistent, creator-gated task graph to BRILLA OMNIA.

## What it does

- Accepts a goal and 1–20 typed steps with dependency IDs.
- Rejects duplicate IDs, missing dependencies, self-dependencies, and dependency cycles.
- Persists plans, step state, results, and audit events in the configured OMNIA SQLite database.
- Requires creator approval before a step can be claimed.
- Makes a step claimable only after every dependency has succeeded.
- Records bounded JSON results and marks a plan complete when all steps have succeeded.

## API

All endpoints require the existing `X-OMNIA-KEY` authentication. Creator-only operations also require the existing `X-CREATOR-ID`.

- `POST /omnia/cognition/plans`: create a plan.
- `GET /omnia/cognition/plans/{plan_id}`: inspect plan, steps, and event history.
- `POST /omnia/cognition/plans/{plan_id}/approve`: creator approval.
- `POST /omnia/cognition/plans/{plan_id}/next`: claim the next dependency-ready step.
- `POST /omnia/cognition/plans/{plan_id}/steps/{step_id}/complete`: record a step result.

Example request:

```json
{
  "goal": "Prepare a sourced research brief",
  "steps": [
    {"id": "collect", "title": "Collect primary sources", "depends_on": []},
    {"id": "verify", "title": "Verify claims against sources", "depends_on": ["collect"]},
    {"id": "write", "title": "Write the brief with citations", "depends_on": ["verify"]}
  ]
}
```

## Explicit limitations

This is a task-graph and state-management foundation, not an autonomous reasoning model. A claimed step is not automatically executed and does not receive tool permissions. External actions remain behind the existing approval and tool controls. The runtime does not independently verify factual correctness. Production deployment requires a dedicated service, durable volume, configured secrets, backup/restore validation, and a separate deployment approval.
