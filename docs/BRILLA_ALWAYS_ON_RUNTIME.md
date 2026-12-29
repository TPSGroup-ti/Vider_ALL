# Brilla Always-On Runtime

## What this release provides

- A separate supervisor process that runs independently from the API process.
- A persistent heartbeat written to the shared SQLite database every 30 seconds.
- An owner-authenticated API endpoint at `GET /agent/runtime/status` that reports worker liveness and task counts.
- An explicit approval endpoint at `POST /agent/tasks/{task_id}/approve`. Only tasks in the `planned` state with a registered tool can be approved.
- The worker claims only `approved` tasks, invokes the registered HTTPS tool, and records success or failure. It sends an `Idempotency-Key` equal to the task ID and disables redirects.
- Stale `running` tasks are returned to `approved` after the recovery lease expires. Tool endpoints should honor the idempotency key because recovery is at-least-once delivery.

The worker does **not** execute arbitrary shell commands, code from prompts, or unapproved tasks. Approval remains an owner action. This release is an always-on task runner for explicitly registered HTTPS tools, not an unrestricted self-modifying agent.

## Run with Docker Compose

Create a private `.env` file with strong, unique values for `AGENT_API_KEY` and `CRISTAL_UPDATE_API_KEY`. Do not commit the file or send secrets in chat.

```bash
docker compose -f docker-compose.brilla.yml up -d --build
docker compose -f docker-compose.brilla.yml ps
docker compose -f docker-compose.brilla.yml logs -f brilla-runtime-worker
```

The API and worker share the `brilla_data` named volume. Cristal audit records use the separate `cristal_data` volume. Both services use `restart: unless-stopped`; the worker waits for the API health check before starting.

## API

- `GET /agent/runtime/status` — requires `X-API-Key`; reports worker heartbeat age and task counts.
- `POST /agent/tasks/{task_id}/approve` — requires `X-API-Key`; body accepts a JSON `payload` and queues the task for the worker.

Tasks are created by `POST /agent/think`. A task must have a registered HTTPS tool selected before approval. The worker refuses all task execution unless `AGENT_ALLOWED_TOOL_HOSTS` is configured as a comma-separated allowlist of exact hostnames. Set it in the private `.env` file (for example, only the domains you explicitly own or trust).

## Production requirements and limits

- A continuously running VM/container host is required. A laptop, ChatGPT session, or a free web service that sleeps cannot guarantee 24/7 operation.
- Persistent volumes and off-host backups are required before production use. SQLite is intended for a single API/worker pair on one host, not multi-region concurrent writers.
- Configure both API secrets through the hosting provider's secret manager. Never place them in source control.
- Monitor the heartbeat endpoint, disk space, failed tasks, and backup restore tests.
- The worker is not live until a hosting service is configured and a successful deployment is verified. This PR alone does not start a server.
