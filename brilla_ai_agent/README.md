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
