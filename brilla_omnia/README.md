# BRILLA OMNIA 0.1.0

A separate service for registering authorized AI providers, routing tasks by declared capability, requiring creator approval, storing memory and writing audit events. It does not take control of third-party AI systems; it calls only APIs for which the operator has credentials and permission.

## Current scope
- Provider registry with capability discovery.
- OpenAI-compatible chat-completions connector.
- Creator-only provider registration, approval, policy changes and execution.
- Persistent SQLite memory, task state and audit events.
- Authenticated REST API and health summary.
- HTTPS-only provider endpoints; optional exact hostname allowlist.

## Run
Install the repository root requirements, then set secrets in the host's secret manager: OMNIA_API_KEY (long random API secret), OMNIA_CREATOR_ID, OMNIA_DB_PATH and the provider credential environment variable such as OPENAI_API_KEY.

Run: `uvicorn brilla_omnia.main:app --host 0.0.0.0 --port 8000`

Mount persistent storage at `/app/data` when using the Dockerfile. Never commit API keys or `.env` files.

## API flow
1. POST `/omnia/providers` with `X-OMNIA-KEY` and `X-CREATOR-ID`. Example endpoint `https://api.openai.com/v1`, model `gpt-4.1-mini`, key env `OPENAI_API_KEY`, capabilities `['text','summarize']`.
2. POST `/omnia/tasks` with prompt and capability.
3. Inspect the selected provider using GET `/omnia/tasks/{task_id}`.
4. Explicitly approve using POST `/omnia/tasks/{task_id}/approve`.
5. Execute using POST `/omnia/tasks/{task_id}/execute`.

All routes except GET `/` require `X-OMNIA-KEY`. Creator actions additionally require `X-CREATOR-ID`. Use TLS at public ingress and configure `OMNIA_ALLOWED_HOSTS` to an exact hostname allowlist before production.

## Limitations / next increments
This is an integration foundation, not universal AI control. It currently supports the OpenAI-compatible chat-completions contract only. Provider-specific adapters, MCP transport, vector embeddings/RAG, knowledge graph, model evaluation/fallback, rate limits, distributed job queue and external monitoring remain follow-up work. SQLite is for a single service instance; use PostgreSQL before horizontal scaling. Every execution requires creator approval.
