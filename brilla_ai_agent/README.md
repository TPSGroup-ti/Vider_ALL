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


## Free local Coding Agent bridge

The local Ollama + Aider worker can now connect to this Brilla service without exposing the user's PC to inbound internet traffic.

### Server-side API

All routes use the existing `X-API-Key` authentication (`AGENT_API_KEY`):

- `POST /agent/coding/jobs` with JSON `{"prompt":"..."}` queues a coding task.
- `GET /agent/coding/jobs/next` atomically leases the next queued task to one worker.
- `POST /agent/coding/jobs/{job_id}/result` accepts `{"status":"succeeded|failed","result":"...","error":"..."}`.
- `GET /agent/coding/jobs/{job_id}` reads the task status and result.

### Local worker setup (Windows PowerShell)

1. Install Ollama and Python 3.10+; install the repository requirements and Aider:
   `python -m pip install -r brilla_ai_agent/requirements.txt aider-chat`
2. Download the model once: `ollama pull qwen2.5-coder:3b`.
3. Create a dedicated Git worktree on a feature branch. It must be clean; the worker refuses `main`/`master` and dirty worktrees.
4. Set the environment variables in PowerShell (use your real Brilla service URL and the same server-side `AGENT_API_KEY`):
   ```powershell
   $env:BRILLA_AGENT_URL = "https://YOUR-BRILLA-SERVICE"
   $env:BRILLA_AGENT_API_KEY = "YOUR_AGENT_API_KEY"
   $env:BRILLA_WORKSPACE = "C:\path\to\Vider_ALL"
   $env:BRILLA_CODE_MODEL = "qwen2.5-coder:3b"
   ```
5. Start the worker from the repository root:
   `python scripts/brilla-coding-worker.py`

The worker makes outbound HTTPS requests to Brilla, polls for tasks, runs Aider only inside the configured local repository, and posts a bounded text result. It does not run arbitrary shell commands from the server, commit, push, merge, or deploy. Review the resulting Git diff and run tests before merging.

### Important boundaries

- This bridge is opt-in and does not start a worker on Railway or on the user's computer automatically.
- Keep `AGENT_API_KEY` private. Anyone who can submit coding jobs with this key can ask the local worker to modify files in its configured worktree.
- Keep the worker on a dedicated development branch and do not expose Ollama port 11434 publicly.
- No paid model API is used by the local worker; local hardware, electricity, disk and bandwidth are still required.


## Always-On platform registry and repository discovery

Set the Railway service Root Directory to `/brilla_ai_agent`, attach a persistent volume at `/app/data`, and keep a single API replica while using SQLite. The included `railway.toml` configures an HTTP health check and restart-on-exit policy; the Docker image also has a container health check. These improve recovery but cannot guarantee zero downtime or protect against provider, region, account, or storage outages.

New authenticated endpoints:

- `POST /agent/platform/discovery/report` — store a repository discovery snapshot and register discovered components.
- `GET /agent/platform/discovery/latest` — retrieve the latest snapshot.
- `POST /agent/platform/heartbeat` — report a service heartbeat.
- `GET /agent/platform/status` — inspect registered systems, proposals, and service freshness.
- `GET /agent/platform/export` — export the system catalog and proposals as JSON for reuse or migration.

Run a safe static scan from a clean clone (it parses tracked Python source without importing or executing scanned modules):

```bash
pip install -r brilla_ai_agent/requirements.txt
export BRILLA_AGENT_URL="https://your-brilla-api"
export BRILLA_AGENT_API_KEY="your-server-api-key"
export BRILLA_WORKSPACE="$PWD"
python scripts/brilla-discover-systems.py
```

On Windows PowerShell, set the same three environment variables with `$env:NAME="value"` before running the script. The scanner sends source-derived component names, route paths, and capability labels; it does not upload source file contents.

### Availability and durability boundaries

- A persistent Railway volume is required at `/app/data`; without it SQLite data can be lost on replacement/redeploy.
- SQLite is a single-writer, single-replica design. Do not scale this service horizontally until its storage layer is migrated to managed PostgreSQL and tested.
- Configure provider-level backups for the persistent volume and periodically export the platform catalog. Catalog export is not a full database backup and does not include coding-job results or memories.
- Railway restart and health checks provide recovery, not a 100% uptime SLA. Multi-region failover, database backups, alerting, and a second independently deployed API are separate operational work.
- The local Ollama/Aider coding worker is optional and may be offline; the API, catalog, and stored proposals remain available while the hosted API and its storage are healthy.
- All API keys remain server-side. Never expose `AGENT_API_KEY` to browser code.
