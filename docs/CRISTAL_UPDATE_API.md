# Cristal Hardware & Software Update API

This service provides read-only inventory and compatibility checks for the machine
running the API, plus a plan-only update workflow. It does **not** install software,
change drivers, flash firmware, reboot devices, or deploy changes.

## Run

```bash
pip install -r requirements.txt
export CRISTAL_UPDATE_API_KEY='replace-with-a-long-random-secret'
export CRISTAL_CHAIN_PATH='/persistent/private-data/cristal_chain/update_audit.jsonl'
uvicorn cristal_update_api:app --host 127.0.0.1 --port 8160
```

Keep the service on a private network or behind an authenticated gateway. Do not
bind it to a public interface without TLS, network access controls and secret
management. The API key is sent in `X-Cristal-Owner-Key`.

## Endpoints

- `GET /update/health` — minimal liveness response; exposes no inventory.
- `POST /update/check-hardware` — inventory of the API host only.
- `POST /update/check-software` — Python, selected package versions and baseline AI compatibility.
- `POST /update/prepare` — produces a staged update plan; no changes are applied.
- `GET /update/status` — latest in-process checks and audit-chain integrity.

Operational endpoints require `X-Cristal-Owner-Key`. The audit log is JSONL with
SHA-256 hash links. For durable production use, put the chain path on private
persistent storage and back it up. The chain is tamper-evident, not a substitute
for signed external backups or access controls.

## Scope and limitations

Hardware facts describe only the current API host. They do not discover remote
Sky Island devices. GPU details and model-specific compatibility require a
separate, explicitly configured inventory agent and vendor compatibility data.
The preparation endpoint only recommends order of operations. Every actual update
requires a separate owner-approved deployment workflow with backup and rollback.
