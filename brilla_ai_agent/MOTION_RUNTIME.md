# MOTION Runtime v2

MOTION is integrated into the Brilla API as a persistent agent registry and approval-gated action queue.

## Endpoints

All endpoints require the existing `X-API-Key` authentication used by Brilla.

- `POST /agent/motion/agents` — create a persistent agent; optionally include a registered `tool_id`.
- `POST /agent/motion/agents/{agent_id}/tool` — assign an existing registered HTTPS tool to an agent.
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
4. Assign a registered HTTPS tool to the agent. Tools are registered through `POST /agent/tool/register` and must pass Brilla's URL validation.
5. Run the dedicated `motion-worker` container. It claims approved actions, sends a bounded JSON payload to the assigned tool, and reports `succeeded` or `failed`.
6. The worker never runs shell commands or evaluates user-provided code. External side effects are limited to the explicitly registered tool endpoint.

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


## Running the dedicated worker

The Docker Compose file adds a separate `motion-worker` service. It waits for the Brilla API health check, polls the approved-action queue, and uses the same `AGENT_API_KEY`.

Required environment:
- `AGENT_API_KEY`: shared Brilla API key (keep secret).
- `BRILLA_API_URL`: HTTPS Brilla API URL, or the private Compose service URL `http://brilla-coding-api:8000`.

A worker is not automatically deployed by this change. Build and runtime tests must pass, and a hosting environment must be configured with a persistent database volume before production use.
