# Q&A Defense Bank (Professor / Client)

Use this in Q&A mode. Format per question:
- **Short direct answer** (2-3 sentences, speakable)
- **Technical proof** (file paths / mechanism / test or CI evidence)
- **Honest scope / next step** (credible limitation)

## A) Product & Workflow

### Q1. What problem does Gantry solve?
- **Short direct answer:** Gantry manages software work in a controlled funnel where humans and agents can collaborate, but humans keep approval authority. It prevents "AI did something" from becoming untraceable or unsafe.
- **Technical proof:** Workflow and roles in `README.md`; stage machine in `app/schemas/cards.py` and `app/services/cards.py`; UI in `frontend/src/views/BoardView.vue`.
- **Honest scope / next step:** It is a strong foundation, not a full enterprise PM suite (no advanced planning/forecasting yet).

### Q2. Why a fixed workflow (`spec -> ready -> building -> checks -> validation -> done`)?
- **Short direct answer:** A fixed workflow makes progress measurable and auditable. Each stage has a purpose and limits who can move work forward.
- **Technical proof:** `STAGE_ORDER`/transitions in `app/schemas/cards.py`; transition rules in `app/services/cards.py`; rules panel in `frontend/src/components/RulesPanel.vue`.
- **Honest scope / next step:** Workflow is intentionally fixed now; custom workflows can be a future feature.

### Q3. Why "builder cannot validate their own card"?
- **Short direct answer:** This enforces separation of duties. The person/agent that built the change should not be the final approver.
- **Technical proof:** `self_validation_blocked` logic in `app/services/cards.py`; covered by stage/security tests (e.g., `tests/test_stage_machine.py`, `tests/test_multi_agent_e2e.py`).
- **Honest scope / next step:** Current rule is role/workflow based; more granular review policies can be added later.

## B) Architecture & Stack

### Q4. Why FastAPI + layered architecture?
- **Short direct answer:** FastAPI gives a clear typed HTTP API, and layering keeps responsibilities clean. This makes the system easier to test, explain, and change safely.
- **Technical proof:** `app/api/*` (routes), `app/schemas/*` (validation), `app/services/*` (rules), `app/repositories/*` (data access), `app/main.py` (composition).
- **Honest scope / next step:** For very large scale, we would add more observability and service-level operational tooling.

### Q5. Why Vue 3 + PrimeVue + generated API client?
- **Short direct answer:** Vue 3 gives a modern reactive UI, PrimeVue speeds up consistent components, and the generated client keeps frontend types aligned with backend contracts. We also built a Persian RTL UI with theme support for real usability.
- **Technical proof:** `frontend/package.json`, `frontend/src/main.ts`, `frontend/src/views/*`, `frontend/src/components/*`, `frontend/src/client/*`, `frontend/openapi-ts.config.ts`.
- **Honest scope / next step:** UI can be further optimized with more E2E browser tests and performance profiling.

### Q6. Why PostgreSQL + Alembic instead of NoSQL?
- **Short direct answer:** Our domain needs relations, constraints, and transactional consistency (cards, actors, comments, PRDs, invites, audit). PostgreSQL + Alembic gives strong integrity and versioned schema evolution.
- **Technical proof:** `app/models/tables.py`; migrations in `migrations/versions/` (7 revisions); `docs/demo_queries.sql` (joins, constraints/index checks).
- **Honest scope / next step:** NoSQL can fit some workloads, but this workflow/audit domain benefits more from relational guarantees.

### Q7. Why both Memory and PostgreSQL repositories?
- **Short direct answer:** Memory repo makes tests fast and deterministic; PostgreSQL repo provides real persistence. The repository pattern lets services use one business-rule layer.
- **Technical proof:** `app/repositories/memory.py`, `app/repositories/postgres.py`, `app/repositories/factory.py`; tests run without needing external DB by default.
- **Honest scope / next step:** We still need environment-specific integration testing discipline for production DB behavior.

## C) Security (OWASP / Auth / AI)

### Q8. How do you prevent prompt injection from causing unauthorized actions?
- **Short direct answer:** The model cannot directly execute write actions. It creates a signed proposal, and a human must explicitly confirm it before the backend executes the action.
- **Technical proof:** `app/services/chat_agent.py` (tool/proposal flow), `app/services/chat_proposals.py` (signed token, args hash, expiry, single-use), `app/api/chat.py` confirm endpoint.
- **Honest scope / next step:** This is strong control, but we still keep improving monitoring and policy rules for new tool types.

### Q9. How does authentication and session invalidation work?
- **Short direct answer:** We use JWT auth with Argon2id password hashes and DB-authoritative identity checks. When a password changes, token version increments and old JWTs are rejected.
- **Technical proof:** `app/services/auth.py` (hash/issue/verify), `app/api/deps.py` (role + token_version DB checks), `app/repositories/*` user token_version updates, migration `migrations/versions/c3d4e5f6a7b8_add_user_token_version.py`.
- **Honest scope / next step:** Next production steps can include refresh-token rotation and centralized revocation lists for multi-device/session management.

### Q10. How are brute-force login attempts handled?
- **Short direct answer:** Login attempts are rate-limited per IP and per username+IP, and only failures count toward lockout. Successful logins do not penalize legitimate users.
- **Technical proof:** `app/rate_limit.py` (`peek`/`hit`/`reset_key`), `app/api/auth.py` login flow; tests in `tests/test_auth.py`.
- **Honest scope / next step:** In-memory limiter is per process; Redis/shared limiter is the next step for multi-instance deployment.

### Q11. What about OWASP Top 10:2025 coverage?
- **Short direct answer:** We mapped the main risks to concrete controls: RBAC/service authorization, safe defaults/headers, dependency audits, strong auth, input sanitization, audit logging, and fail-closed error handling.
- **Technical proof:** `docs/architecture.md` section 12 (OWASP Top 10:2025), `app/main.py` (CSP/headers), `app/services/audit.py`, `app/schemas/cards.py`, `.github/workflows/ci.yml`.
- **Honest scope / next step:** Security is continuous; we still track remaining spec/hardening items (e.g., proxy headers, production infra controls).

### Q12. How do you handle secrets and sensitive data?
- **Short direct answer:** Secrets are env-based and not hardcoded or logged; production requires a strong JWT secret and health output is trimmed in production. Invite tokens are stored as hashes, not plaintext.
- **Technical proof:** `app/config.py`, `app/main.py` production checks, `app/api/meta.py` health trimming, `app/services/auth.py` invite hash; `.env` is ignored.
- **Honest scope / next step:** Full production secret management (vault/KMS/rotation automation) is an infrastructure next step.

## D) Data / Concurrency / Reliability

### Q13. How do you prevent race conditions (e.g., two agents claim same card)?
- **Short direct answer:** Critical operations use atomic DB conditions and checks, so only one valid claimant/update wins. Conflicts return explicit errors.
- **Technical proof:** Atomic claim logic in `app/repositories/postgres.py` / service flow; optimistic version checks (`expected_version`) in schemas/services; tests like `tests/test_cards_crud.py` and `tests/test_multi_agent_e2e.py`.
- **Honest scope / next step:** We can extend CAS/version checks to more endpoints as the product grows.

### Q14. How is schema quality enforced in the database?
- **Short direct answer:** We use Alembic migrations and DB-level constraints/indexes, not only application validation. This protects data integrity even if a bug slips into app code.
- **Technical proof:** `migrations/versions/*` (7 revisions), `app/models/tables.py`, `docs/demo_queries.sql` query 8 (constraints/indexes).
- **Honest scope / next step:** More domain-specific checks can be added as business rules expand.

### Q15. What is the audit trail and why two layers?
- **Short direct answer:** We log structured security/business events (`gantry.audit`) and also persist audit records in DB (`audit_log`). This supports both runtime monitoring and historical investigation.
- **Technical proof:** `app/services/audit.py`, `app/api/deps.py` request/token context, DB audit usage in repositories, `docs/demo_queries.sql` query 6.
- **Honest scope / next step:** Centralized log shipping/alerting dashboards can be added in production.

## E) Runner / Agent Execution

### Q16. How does the runner avoid corrupting the local repo?
- **Short direct answer:** The runner executes in an isolated temporary git worktree/branch, not the caller's current checkout. It checks command exit codes and cleans up the worktree.
- **Technical proof:** `app/worker/runner.py` (`git worktree add/remove`, start SHA, subprocess checks).
- **Honest scope / next step:** For production scale, runner jobs should move to isolated workers/containers with queue orchestration.

### Q17. What prevents fake or broken agent progress?
- **Short direct answer:** The runner fails closed: if there are no file changes, or tests fail, or git commands fail, it does not move the card to checks. It posts a failure comment instead.
- **Technical proof:** `app/worker/runner.py` no-change path, test run path, transition only on success; `tests/test_runner.py`, `tests/test_worker_runner.py`.
- **Honest scope / next step:** We can add richer artifact storage (logs, reports) and policy checks per project type.

## F) QA, Recheck, and Delivery

### Q18. How were QA/Recheck findings handled?
- **Short direct answer:** We fixed findings in focused steps and validated with tests/CI. The recent recheck closed backend/runtime issues (N-1..N-8), and final cleanup closed N-5, N-7, A02, CI, and docs alignment.
- **Technical proof:** Git history on `main` (S31/S32 merges), `docs/architecture.md` section 12 updates, `.github/workflows/ci.yml`, `app/worker/runner.py`, `app/services/chat_proposals.py`, `app/api/auth.py`.
- **Honest scope / next step:** Some spec-policy decisions (e.g., deletion policy) remain product decisions, not hidden bugs.

### Q19. What proves quality today?
- **Short direct answer:** We have automated backend tests, migration checks, frontend typecheck/build, and dependency audits in CI. The local suite currently collects 606 tests.
- **Technical proof:** `tests/` (606 collected), `.github/workflows/ci.yml`, local verification commands (`pytest -q`, `npm audit --audit-level=high`, `npx vue-tsc -b`, `npm run build`, `pip-audit`).
- **Honest scope / next step:** Add more browser-level E2E tests for full UI flows.

### Q20. Is this production-ready?
- **Short direct answer:** It is a strong, defensible MVP with real security and engineering controls, but not "big-company production complete". The core architecture and controls are in place.
- **Technical proof:** Auth/RBAC/audit/rate-limit/CSP/CI/migrations in code (`app/`, `frontend/`, `migrations/`, `.github/workflows/ci.yml`).
- **Honest scope / next step:** Next steps: Redis rate-limit for multi-instance, containerization/deploy pipeline, monitoring/alerts, backup/restore drills, and expanded E2E tests.

## G) Hard "Professor/Client" Questions

### Q21. Why not let the AI directly change the board?
- **Short direct answer:** Because direct AI writes are risky and hard to trust. We require explicit human confirmation for write actions.
- **Technical proof:** Proposal-confirm design (`app/services/chat_proposals.py`, `app/api/chat.py`), chat UI confirm flow.
- **Honest scope / next step:** Read-only AI assistance can be broader; write actions should remain gated.

### Q22. What happens if two people edit the same card?
- **Short direct answer:** The system uses version-aware updates (optimistic concurrency) and rejects stale updates with conflict. This prevents silent overwrites.
- **Technical proof:** `expected_version` in card schemas; version checks in services/repos; conflict tests.
- **Honest scope / next step:** UI can further improve merge/conflict messaging.

### Q23. Why store invite token hash instead of raw token?
- **Short direct answer:** Raw invite tokens are sensitive secrets. Storing only hashes reduces damage if DB data is exposed.
- **Technical proof:** `app/services/auth.py` invite hashing/lookup; `invites` table/migration; demo query 7 shows hash prefix only.
- **Honest scope / next step:** Add invite lifecycle admin UI and audit views for operations.

### Q24. Can this scale?
- **Short direct answer:** The architecture is ready for growth (layered backend, PostgreSQL, CI, modular frontend), but some single-process choices need production upgrades. The main next step is shared infra for rate limits/jobs.
- **Technical proof:** Repository pattern, Postgres migrations, CI workflow, runner isolation.
- **Honest scope / next step:** Scale path: Redis limiter, queued workers, container deploy, observability/metrics, load testing.
