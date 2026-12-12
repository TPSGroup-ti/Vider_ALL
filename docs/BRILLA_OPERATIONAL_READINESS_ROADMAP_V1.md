# BRILLA Operational Readiness & Capability Roadmap v1

**Owner:** TPS Group  
**Status:** Engineering plan; not a declaration of production readiness  
**Last reviewed:** 2026-12-13

## Purpose

Turn Brilla into a dependable, permissioned AI operations assistant that can complete approved work end-to-end, report evidence, and stop safely when authority, funding, or technical prerequisites are missing.

This roadmap does not claim that Brilla is AGI or that it can perform every task. Capability is considered available only after implementation, automated tests, integration tests, and an observable successful run.

## Current evidence snapshot

| Area | Evidence/status | Readiness |
|---|---|---|
| AI federation | PR #5 is open and unmerged | Proposed; not operational |
| Bounded autonomous governance | PR #6 is open and unmerged; depends on #5 | Proposed; not operational |
| Finance ledger and spend authorization | PR #7 is open and unmerged; does not execute payments | Proposed; not operational |
| Budget envelope | PR #8 is open and unmerged; target budget is not funding | Proposed; not operational |
| Identity/document vault | No dedicated private vault provisioned; no user documents stored | Not available |
| Computer/desktop operations | Remote desktop connectivity and permissions not verified in this release | Not verified |
| Deployment operations | Railway production environment has existing services but no active latest deployments for most services; Vider-Enjoy-API latest deployment is FAILED | Not ready |
| Persistent storage | Existing Railway volume is dedicated to Ollama model cache; no Brilla Vault volume or bucket | Not available |
| Monitoring/recovery | Must be verified with live health checks, logs, alerts, backup and restore drills | Not verified |

## Capability contract

Brilla may act autonomously only within explicit, revocable scopes:

- **May self-execute:** low-risk, reversible tasks in an isolated development or staging environment, within configured resource and spend limits.
- **Must request owner approval:** production changes, external account actions, purchases, payments, legal commitments, identity-document submission, data sharing, destructive actions, and permission changes.
- **Must refuse:** stealth installation, unauthorized access, propagation without opt-in, bypassing authentication/consent, impersonation, or disabling security controls.
- Every action must record the initiating principal, scope, decision, inputs/outputs, timestamps, and outcome. Provide a global stop switch and per-integration revocation.

## Workstreams and acceptance criteria

### 1. Secure Personal Knowledge & Identity Vault

- Provision a dedicated private storage project/bucket; do not reuse an unrelated production database without a reviewed isolation design.
- Encrypt documents client-side or with envelope encryption; keep master keys in a managed secret/KMS facility, never in source control or logs.
- Use authenticated owner accounts, least-privilege service identities, per-document access scopes, purpose-bound consent, revocation, and immutable access audit events.
- Store searchable metadata separately from encrypted blobs. Never put identity documents in GitHub, prompts, analytics, or ordinary application logs.
- Implement upload, list, retrieve, delete/retention, export, backup, restore, and key-rotation workflows.
- Acceptance: unauthorized access tests fail closed; authorized owner can upload and retrieve a test document; revocation blocks subsequent access; backup restore and key rotation are demonstrated.
- Do not ingest real identity documents until secure upload, access control, key custody, and restore tests pass.

### 2. Agent Runtime & Autonomous Governance

- Merge and integrate the federation, governance, finance, and budget work in dependency order only after reviewing diffs and CI.
- Replace process-local budget counters with concurrency-safe persistent accounting before multi-worker production.
- Derive owner approval from authenticated admin identity and signed/verified approval records, never from caller-supplied booleans.
- Add durable job state, retries with idempotency, timeouts, cancellation, policy evaluation, and human escalation.
- Acceptance: tests prove policy boundaries, budget enforcement under concurrency, idempotency, audit completeness, and kill-switch behavior.

### 3. Development & Deployment Operations

- Keep development, staging, and production isolated.
- Add preflight checks for repository, branch, diff, tests, secrets, resource limits, migration/rollback plan, and cost.
- Require explicit owner approval before production deploy, irreversible migrations, or paid resource upgrades.
- Acceptance: a staging deployment is built from a pinned commit, health-checked, smoke-tested, and rolled back in a controlled exercise.

### 4. Computer & Browser Operations

- Connect only owner-authorized desktop/browser sessions and approved applications.
- Use scoped credentials, session expiry, visible activity, confirmation for sensitive actions, and emergency disconnect.
- Acceptance: demonstrate a harmless end-to-end task in a test account; prove session revocation and audit logging.

### 5. Finance & Service Operations

- Treat target budgets as planning values only. Spend authority must be bounded by verified available funds and provider-enforced limits.
- Reconcile income against verified payment processor settlement; never treat caller-entered income as cash.
- Payment execution requires an explicitly connected, authenticated payment provider and owner approval per configured policy.
- Acceptance: ledger reconciliation, duplicate prevention, spend caps, refund/failed-payment handling, and owner-visible reports pass tests.

### 6. Reliability, Security & Observability

- Add structured logs with secrets and personal data redacted, metrics, traces, alerts, health endpoints, and incident runbooks.
- Add dependency/security scanning, secret scanning, backup verification, restore drills, and disaster-recovery objectives.
- Acceptance: automated tests and a staged failure/recovery exercise produce inspectable evidence.

## Execution order

1. Review PR #5–#8 diffs, CI, dependency graph, and security implications; do not merge solely because they are mergeable.
2. Repair and verify a non-production deployment path. Production services remain untouched.
3. Implement the Vault behind a dedicated private storage boundary; confirm provider, region, retention, key custody, and recurring costs before provisioning paid resources.
4. Implement authenticated governance and durable job execution.
5. Connect approved desktop/browser operations with explicit scopes.
6. Complete finance reconciliation and provider integration only after legal ownership and payment authority are verified.
7. Run end-to-end acceptance tests, security review, backup restore, and owner sign-off.

## Current blockers requiring owner/provider action

- Select and approve a dedicated private storage provider/project and region, after reviewing recurring cost and data residency.
- Confirm a supported staging environment and billing plan before provisioning or deploying resources.
- Complete authenticated desktop pairing if computer control is required.
- Connect payment provider and verify its settlement/authorization model before any real payment capability.
- Provide real documents only through the authenticated Vault upload flow after it passes security acceptance.

## Release gates

No production release until all of the following are true:

- CI and integration tests pass on the exact release commit.
- Security review finds no unresolved critical/high issues.
- Authentication, authorization, RLS/storage policies, and secrets handling are verified.
- Backup and restore are tested.
- Spend/resource limits are enforced by the provider or trusted backend.
- Rollback and incident response are documented.
- Owner explicitly approves the production change.

## Reporting format

For each capability, report **Implemented / Tested / Connected / Operational** separately and attach evidence (commit, CI run, health check, test result, or provider confirmation). Never label a capability operational based only on code existing or a PR being open.
