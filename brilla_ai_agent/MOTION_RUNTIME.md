# MOTION Runtime v2

MOTION is integrated into the Brilla API as a persistent agent registry and approval-gated action queue.

## Endpoints

All endpoints require the existing `X-API-Key` authentication used by Brilla.

- `POST /agent/motion/agents` — create a persistent agent.
- `GET /agent/motion/agents` — list agents.
- `POST /agent/motion/agents/{agent_id}/goal` — set an agent goal.
- `POST /agent/motion/agents/{agent_id}/data` — store external input for an agent.
- `POST /agent/motion/agents/{agent_id}/cycle` — create an inert action proposal from the current goal.
- `POST /agent/motion/actions/{action_id}/approve` — explicitly approve a proposal and queue it.
- `GET /agent/motion/actions/next` — atomically claim the next approved action for a worker.
- `POST /agent/motion/actions/{action_id}/result` — record a worker result.
- `GET /agent/motion/status` — show agent and action counts.

## Lifecycle

1. Create an agent and set its goal.
2. Request a cycle. This creates a `proposed` action only; no external work is executed.
3. Review and explicitly approve the action.
4. An authenticated worker may claim the queued action and execute only its separately configured, permitted task.
5. The worker reports `succeeded` or `failed`.

## Safety and operational limits

- The cycle planner is deterministic scaffolding, not an LLM, AGI, or autonomous learning system.
- Proposals never execute until explicitly approved.
- This module does not execute arbitrary shell commands, invoke arbitrary URLs, commit code, merge pull requests, or deploy.
- State is stored in the Brilla SQLite database at `AGENT_DB_PATH`; production must use the existing persistent volume.
- SQLite is a single-writer/single-replica design. Do not scale horizontally without a tested PostgreSQL migration.
- A hosted service can be configured for continuous availability, but no software can promise uninterrupted 24/7 operation.

## Testing

Run from the repository root:

```bash
python -m unittest brilla_ai_agent.test_motion_runtime
```
