# Brilla AI Agent Engine 2.0

An isolated REST service for Brilla and Vider. It does not alter existing Brilla application code or databases.

## Deploy
Create a Railway service from this repository and set its **Root Directory** to `/brilla_ai_agent` (or use the repository Dockerfile path). Add a persistent volume mounted at `/app/data`.

Required environment variable:
- `AGENT_API_KEY`: long random secret; never expose it in browser code.

Optional:
- `AGENT_DB_PATH=/app/data/agent.db`
- `AGENT_ALLOWED_TOOL_HOSTS=api.example.com,tools.example.com` (comma-separated exact host allowlist)
- `AGENT_REQUEST_TIMEOUT=30`

## API
- `GET /` health
- `POST /agent/tool/register`
- `GET /agent/tools`
- `POST /agent/memory/save`
- `GET /agent/memory/list`
- `POST /agent/think`
- `POST /agent/execute`
- `GET /agent/tasks/{task_id}`

All endpoints except health require `X-API-Key: <AGENT_API_KEY>`.

## Brilla integration
Call the service from Brilla's server-side backend using its base URL and API key stored as server environment variables (`BRILLA_AGENT_URL`, `BRILLA_AGENT_API_KEY`). Do not put the key in frontend JavaScript. Connect Brilla to `/agent/think`, then present the proposed tool and request authorization before calling `/agent/execute` for consequential actions.

## Safety
Only HTTPS tool URLs are accepted. Private/local IP targets are rejected. Set an exact host allowlist for production. Use a persistent volume for SQLite; for multiple replicas, migrate storage to PostgreSQL before scaling. Tool endpoints must still enforce their own authentication and authorization.


## Integrated BRILLA OMNIA
BRILLA OMNIA is mounted inside this same FastAPI service; no second service is required.
Its API is available under `/omnia`, while the existing `/agent` API and its SQLite database remain unchanged.

Required additional environment variables:
- `OMNIA_API_KEY`: separate long random secret for OMNIA routes (header `X-OMNIA-KEY`).
- `OMNIA_CREATOR_ID`: creator identity used by the approval gate (header `X-CREATOR-ID`).
- `OMNIA_DB_PATH=/app/data/omnia.db`: persistent OMNIA database path.
- `OMNIA_ALLOWED_HOSTS=api.example.com`: exact comma-separated provider hostname allowlist. Empty values reject provider registration.
- `OMNIA_MCP_ALLOWED_HOSTS=mcp.example.com`: exact comma-separated MCP hostname allowlist. Empty values reject MCP network access.
- Provider credentials such as `OPENAI_API_KEY` must be stored as Railway service secrets, never committed to Git.

### OMNIA API routes (same host)
- `/omnia/providers`, `/omnia/tasks`, `/omnia/tasks/{id}/approve`, `/omnia/tasks/{id}/execute`
- `/omnia/knowledge/documents`, `/omnia/knowledge/documents/embed`, `/omnia/knowledge/search`
- `/omnia/knowledge/graph`, `/omnia/mcp/tools`, `/omnia/mcp/calls`
- `/omnia/agents/requests`, `/omnia/evaluate`, `/omnia/audit`

OMNIA routes require `X-OMNIA-KEY`; creator-only operations also require `X-CREATOR-ID`.
The legacy Brilla Agent routes continue to require `X-API-Key`. Existing `AGENT_DB_PATH` data is not migrated or overwritten.


## BRILLA SKYNET v1 — Opt-in AI Federation

The first release provides a consent-based peer registry and control plane only.
Each peer is registered by the creator with an HTTPS endpoint, declared
capabilities, and an explicit consent version. A one-time peer token is returned
at registration; only its SHA-256 hash is stored. Peers can heartbeat and revoke
their own membership. The creator can revoke peers or pause/resume discovery
with the global federation kill switch.

This release does **not** install agents, scan for third-party AI systems,
propagate code, bypass access controls, or remotely execute peer commands.
Federated execution is intentionally disabled; any future task exchange must add
per-task scopes, peer-side approval, signed requests, rate limits, audit trails,
and a separately reviewed protocol.

Set `OMNIA_FEDERATION_DB_PATH=/app/data/federation.db` on persistent storage
(or retain the shared OMNIA database path). Keep `OMNIA_API_KEY` and
`OMNIA_CREATOR_ID` in the hosting provider's secret manager.

Routes (under `/omnia`):
- `GET /federation/status`, `GET /federation/peers?capability=...`
- `POST /federation/peers` (creator only; explicit consent required; token shown once)
- `POST /federation/heartbeat` and `POST /federation/self/revoke` (peer token)
- `POST /federation/peers/{id}/revoke`, `PUT /federation/state`, `GET /federation/audit` (creator only)

All routes also require `X-OMNIA-KEY`. The creator-only routes require
`X-CREATOR-ID`. Peer routes additionally require `X-FEDERATION-TOKEN`.


## BRILLA AGI Cognitive Architecture 1.0 — bounded development release

This is a seven-module cognitive foundation, not a claim of AGI or production readiness.
The modules are evidence-grounded reasoning, consent-based continuous-learning review,
persistent provenance-aware memory, approval-gated DAG planning, test-and-owner-gated
self-improvement evaluation, hypothesis/observation tracking, and fail-closed safety
governance. All stateful AGI modules use `OMNIA_AGI_DB_PATH` (defaults to
`OMNIA_DB_PATH`, then `data/omnia_agi.db`).

Authenticated routes (mounted under `/omnia`):
- `POST /agi/reason`
- `POST /agi/learning/feedback`, `POST /agi/learning/{id}/approve`
- `POST /agi/memory`, `GET /agi/memory/search`
- `POST /agi/plans`, `POST /agi/plans/{id}/approve`, `POST /agi/plans/{id}/next`
- `POST /agi/improvements/evaluate`
- `POST /agi/discovery/hypotheses`, observation and assessment routes
- `POST /agi/governance/evaluate`

Creator authorization is required for state changes. Learning feedback requires explicit
consent and owner review before becoming an approved insight. Plans require owner approval
before steps can be claimed. Self-improvement evaluates supplied test/score evidence only;
it does not edit source files, merge code, or deploy. Scientific discovery records
observations and provenance; it does not execute arbitrary experiment code. The current
memory search is lexical, not vector/semantic retrieval. Governance auto-approves only
low-risk reversible sandbox work; production and external operations require human review.

Before production use, validate shared-database concurrency, backups/restore, migration
strategy, API-level authorization tests, observability, and persistent budget/audit controls.
