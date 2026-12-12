# Vela Computer AI

Isolated FastAPI service foundation for personal desktop orchestration, intended to integrate with Vela Core and Brilla.

## Current capabilities
- API-key authentication with one-time key disclosure at registration; only a SHA-256 digest is stored.
- PBKDF2-HMAC-SHA256 password hashing with per-password random salt.
- Owner-scoped VM metadata and SQLite persistence.
- Provider interfaces for VM lifecycle, desktop execution, and cloud synchronization.
- Allow-listed, bounded desktop commands and an audit log.
- Fail-closed behavior: without a real provider, VM start and cloud sync return HTTP 503 and never claim success.

## Run locally
From repository root:

```bash
python -m pip install -r requirements.txt
export COMPUTER_AI_DB_PATH=./data/computer_ai.sqlite3
uvicorn computer_ai.main:app --host 127.0.0.1 --port 8787
```

Open `/docs` for the API schema. Register using `POST /auth/register`; save the returned API key securely. Send it as `X-API-Key` on authenticated requests.

## Endpoints
- `GET /` — health and provider readiness
- `POST /auth/register`, `GET /auth/me`
- `POST /vm`, `GET /vm`, `GET /vm/{vm_id}`
- `POST /vm/{vm_id}/start`, `POST /vm/{vm_id}/stop`
- `POST /vm/{vm_id}/desktop/command`
- `POST /cloud/sync-now`

## Provider integration is intentionally not faked
A deployment must inject implementations of `VMProvider`, `DesktopExecutor`, and `CloudProvider` through the service composition layer. No Windows VM, remote desktop session, cloud account, or billing provider is provisioned by this repository change. Select and configure an actual infrastructure provider, network isolation, credentials vault, and persistent volume before enabling those capabilities.

The default API currently has no provider adapters configured. It is safe to run for API and metadata testing, but not yet a production remote-desktop product.

## Security / production checklist
- Terminate TLS at a trusted ingress; never expose API keys in query strings.
- Put SQLite on a persistent volume for a single instance, or replace it with managed PostgreSQL before horizontal scaling.
- Add rate limiting, API-key rotation/revocation, account recovery, and email verification before public registration.
- Store provider credentials in a secrets manager; do not accept or persist raw cloud credentials through this API.
- Restrict VM networking and egress; isolate each tenant and desktop session.
- Add explicit approval for destructive actions. Shell execution and file deletion are deliberately not exposed.
- Configure backups, monitoring, retention, and incident response before production.
- Billing endpoints and payment collection are intentionally absent.

## Tests
```bash
pytest -q tests/computer_ai
```
