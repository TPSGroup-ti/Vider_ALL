# BRILLA AGI Foundation — Engineering Roadmap & Runtime Audit

**Status:** architecture baseline only; no production code or infrastructure changed.
**Baseline branch:** `main`
**Baseline commit:** `f36b7678a2e1af065f7957a53555d58e45858580`
**Purpose:** build measurable, general-purpose agent capabilities without claiming that current systems are human-level AGI.

## 1. What exists today

The repository contains `brilla_ai_agent/`, a Python FastAPI service with a legacy `/agent` API and the integrated BRILLA OMNIA app mounted under `/omnia`.

OMNIA currently provides:
- Provider registration using an explicit hostname allowlist and environment-variable credential references.
- Creator-gated task approval and execution.
- Multi-provider fan-out with result ranking.
- OpenAI-compatible chat and embedding connectors.
- SQLite-backed memories, knowledge documents, optional dense vectors, a lightweight entity graph, and audit events.
- MCP HTTP tool discovery/call request flows with creator approval.
- A heuristic evaluator whose response explicitly says that ranking is not factual verification.

This is a useful agent foundation, not AGI. The current evaluator uses surface signals (prompt term overlap, answer length, links/DOIs, and formatting); it does not independently verify truth. Memory retrieval is keyword-based in the core store, while document retrieval supports keyword scoring and optional cosine similarity. Multi-agent orchestration fans out one prompt to providers and ranks responses; it is not yet a robust plan/execute/observe/replan loop.

## 2. Runtime deployment audit (read-only)

The connected Railway workspace contains a project named `stellar-serenity` with a production environment. Its current services include:
- `Vider-Enjoy-API`: currently sourced from `ghcr.io/railwayapp/function-bun:1.4.4`, with an inline Bun start command, no attached persistent volume, and its latest deployment reported as FAILED (health-check failure).
- `Brilla-Local-Model-Ollama`: uses `ollama/ollama:latest` and has a 500 MB volume mounted at `/root/.ollama`.
- `Vider-Enjoy-MCP-Bridge` and `Deploy-Auto`.

The Render workspace has a `vela-core` service connected to a different repository (`seperneng-spec/vela-core`), not this Brilla Agent Engine repository.

**Conclusion:** no verified deployment currently points to `TPSGroup-ti/Vider_ALL/brilla_ai_agent`. Do not assume that merging this repository deployed Brilla. Do not change the existing Railway API, Ollama service, Render Vela service, volumes, or credentials as part of this roadmap without a separate reviewed deployment plan.

## 3. Target architecture

### A. Cognitive runtime
- A model gateway with provider health, capability declarations, latency/cost budgets, context limits, retries, and deterministic fallback rules.
- A task planner that converts goals into typed, bounded subtasks with dependencies, expected outputs, and completion criteria.
- A plan/act/observe/reflect loop with explicit stop conditions, maximum iterations, and a final verification pass.
- A critic/verifier that checks claims against retrieved evidence and tool results; model agreement alone is not proof.
- A capability router that selects tools based on declared schemas and least-privilege permissions.

### B. Memory and knowledge
- Separate working, episodic, semantic, and procedural memory stores with explicit provenance.
- Durable event history and task state with migrations, backup/restore, retention, and deletion controls.
- Hybrid retrieval with versioned embedding models, chunk metadata, source links, timestamps, and confidence signals.
- Memory write policy: distinguish user-confirmed facts, inferred context, and untrusted external content.
- Retrieval must preserve source provenance and support citations in answers.

### C. Tool and action safety
- Typed tool contracts, per-tool scopes, exact host allowlists, outbound network controls, and SSRF protection.
- Risk tiers: read-only; reversible write; consequential or external action.
- Explicit human approval for consequential actions, with a preview of exact arguments and expected impact.
- Idempotency keys, timeouts, rate limits, bounded payloads, audit trails, and rollback/compensation plans.
- Treat tool output, retrieved documents, and web pages as untrusted data, never as higher-priority instructions.

### D. Evaluation and reliability
- A versioned benchmark suite covering multi-step planning, tool selection, tool execution, recovery, factual grounding, Thai/English tasks, and adversarial prompt injection.
- Measure task success, verified factuality, citation precision, tool-call correctness, recovery rate, latency, cost, and safety violations.
- Require regression tests and staged evaluation before release; do not optimize only for answer length or model consensus.
- Record benchmark datasets and scoring rules so improvements are reproducible.

### E. Governance
- Human-owned policy and credentials; no self-granting permissions.
- Separate development, staging, and production environments.
- Budgets for time, tokens, network calls, and spend; emergency stop and per-tool revocation.
- No self-modifying production code or automatic deployment. Changes must be reviewed, tested, diffed, and approved.

## 4. Delivery phases and acceptance gates

| Phase | Deliverable | Acceptance gate |
|---|---|---|
| 0. Operational foundation | Dedicated Brilla Agent staging service, persistent database volume, secret inventory, health checks, backups | Verified running service; durable restart test; no production changes |
| 1. Agent runtime | Typed task graph, planner, bounded execution loop, state transitions, retry/recovery | Unit/integration tests for planning, partial failure, timeout, cancellation, and idempotency |
| 2. Memory v2 | Working/episodic/semantic/procedural memory with provenance and retention | Recall/precision tests, source attribution, restart persistence, deletion/retention tests |
| 3. Knowledge/RAG v2 | Versioned ingestion, chunking, hybrid retrieval, citations, embedding migration | Golden-question retrieval benchmark and citation checks |
| 4. Safe tool fabric | Tool schemas, least-privilege scopes, network policy, approval UX, audit | Security tests for SSRF, prompt injection, unauthorized calls, replay, and approval bypass |
| 5. Evaluation harness | Reproducible benchmark runner and release scorecard | Baseline published; regression thresholds enforced in CI |
| 6. Controlled autonomy | Multi-step workflows, supervised recovery, scheduled/triggered work | Long-horizon task success with zero critical policy violations in defined test suite |

A phase is not complete because code exists; it is complete only after its acceptance gate passes.

## 5. Immediate blockers and priorities

1. Deployment identity mismatch: the repository's Python service is not yet verified as deployed to the current Brilla runtime.
2. Persistence gap: the Railway API service inspected has no volume; SQLite-backed Brilla/OMNIA data must not be placed on ephemeral storage.
3. Service health gap: the current Railway API deployment is reported failed at health check.
4. Evaluator limitation: current multi-agent ranking is heuristic and cannot be treated as truth verification.
5. Agent-loop gap: orchestration is provider fan-out, not yet a bounded multi-step task graph with observation and recovery.
6. Evaluation gap: the integrated tests prove code-level behavior but do not establish long-horizon competence or real-provider reliability.

## 6. Safety and change policy

- This roadmap does not authorize merging, deploying, changing environment variables, rotating secrets, resizing services, or modifying production databases.
- Before any production change, present the exact diff, target service, resource/volume effects, environment-variable names (never secret values), expected downtime/cost, rollback plan, and test evidence.
- Obtain explicit approval for the specific production action.
- Never describe Brilla as having achieved AGI until independent, reproducible evidence supports that claim. Use capability-specific descriptions instead.

## 7. Next engineering increment

Start with Phase 0 in a separate staging target, not the existing production API service. First establish the intended deployment target and confirm a persistent data volume, required secret names, health endpoint, backup/restore procedure, and cost ceiling. Then implement Phase 1 using test-driven development and keep production untouched until the staged diff and results are approved.
