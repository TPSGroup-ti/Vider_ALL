# Brilla Self-Evolving System

This module adds a capability inventory and a controlled system-evolution loop.

## API (all routes require `X-API-Key`)

- `POST /agent/evolution/systems` — register an existing system and its declared capabilities.
- `GET /agent/evolution/systems` — inspect the normalized system inventory.
- `POST /agent/evolution/assess` — compare required capabilities with the inventory and return coverage plus gaps.
- `POST /agent/evolution/proposals` — create an inert system blueprint with status `proposed`.
- `GET /agent/evolution/proposals` — list proposals.
- `POST /agent/evolution/proposals/{proposal_id}/approve` — explicitly approve a proposal and enqueue a bounded coding job for the already-configured local worker.

## Operating loop

1. Register systems and their capabilities.
2. Assess a goal against the inventory.
3. Draft a proposal for a missing capability.
4. Review the proposal and approve it explicitly.
5. The approval endpoint queues a coding task; the local worker edits only its configured clean development worktree.
6. Review the resulting diff and tests, then use the repository's normal PR process.

## Safety boundaries

- Assessment does not create or execute code.
- Proposals are inert until an authenticated approval request.
- Approval queues a coding task only; it does not commit, push, merge, or deploy.
- The local coding worker still refuses protected branches and dirty worktrees.
- Do not give the worker production credentials or expose Ollama's local port.
- The inventory reflects only systems registered through this API; it is not an automatic scan of every external account or service.
- This is a deterministic capability planner, not autonomous AGI. Recommendations depend on the completeness and accuracy of the registered inventory and requested capabilities.
