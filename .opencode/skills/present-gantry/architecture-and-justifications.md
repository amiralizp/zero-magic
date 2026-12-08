# Architecture and Justifications (Gantry / zero-magic)

Grounding sources: `README.md`, `docs/architecture.md`, `app/`, `frontend/`, `migrations/versions/`, `tests/` (606 tests collected), `.github/workflows/ci.yml`.

Use each row as: **What to say** + **Why we built it this way**. Presenter cue is suggested in the right column.

## 1) Overall Layered Architecture

| Layer / Module | What it does (what to say) | Why built this way (توجیه مهندسی) | Presenter cue |
|---|---|---|---|
| `app/api/` (HTTP boundary) | Defines FastAPI routes: auth, cards, comments, assignment, PRDs, chat, meta/health (`app/api/*.py`). Parses/returns HTTP, delegates to services. | Keeps transport separate from business rules. Same rules apply whether called from Vue, chat, or tests. | Show `app/api/` file list and `app/main.py` router registration. |
| `app/schemas/` (Pydantic validation) | Validates request/response shapes and sanitizes text (e.g., `cards.py`, `auth.py`, `chat.py`). Rejects bad payloads with 422. | Fail fast at boundary; prevents malformed/invisible input from entering domain logic. | Open `app/schemas/cards.py` `_clean_text` / `_INVISIBLE_CHARS`. |
| `app/services/` (business rules & RBAC) | Core rules live here: workflow transitions, RBAC, PRD breakdown, auth, chat proposal execution (`services/cards.py`, `auth.py`, `breakdown.py`, `chat_proposals.py`, `audit.py`). | Single source of truth for authorization and domain behavior (not duplicated in UI/routes). | Show `services/cards.py` and explain "service layer = law". |
| `app/repositories/` (Repository pattern) | Data access abstraction (`memory.py`, `postgres.py`, `factory.py`, `errors.py`). Service code calls repository methods. | Same business logic runs on in-memory repo (tests/local) and PostgreSQL (real). Makes tests fast and storage swappable. | Show `repositories/factory.py` and `memory.py` vs `postgres.py`. |
| `app/models/` + `migrations/` (SQLAlchemy + Alembic) | `app/models/tables.py` defines DB models; Alembic migrations evolve schema (`migrations/versions/`, 7 revisions). | Schema is versioned/reproducible; team/reviewer can audit changes. Prevents "works on my DB" drift. | Show `migrations/versions/` and run `alembic current`/mention `upgrade head`. |
| `app/worker/runner.py` (headless agent runner) | Runs an assigned ready card through `opencode` in an isolated git worktree; posts comments and only moves to checks on safe success. | Separates agent execution from UI/API request cycle and protects main workspace from accidental branch/file corruption. | Open `app/worker/runner.py` and point to worktree + checks. |
| `frontend/` (Vue 3 + PrimeVue + RTL) | Vue 3 + TypeScript + Pinia + Vue Router app (`frontend/src/`) with PrimeVue 4, Tailwind 4, Vazirmatn font, RTL Persian UI, 3 themes, generated API client (`src/client/`). | Gives a usable product UI; generated client keeps frontend aligned with backend contract; RTL/themes improve real usability for Persian users. | Show board/login/chat drawer in browser, then `frontend/src/router/index.ts`. |
| `app/web/` (static console/chat assets) | Static `/console` and `/chat` pages served by FastAPI; vendor assets local (`app/web/vendor/`). | Lightweight internal tools/chat shell with strict CSP and no external CDN dependency for vendored assets. | Show `/chat` page and `app/main.py` static mounts/CSP. |

## 2) Workflow & Domain Justifications

| Topic | What it does | Why built this way | Presenter cue |
|---|---|---|---|
| Human-in-the-loop funnel | Fixed stages: `spec -> ready -> building -> checks -> validation -> done` (`schemas/cards.py`, `services/cards.py`). | Makes AI work auditable and controlled; humans keep approval gates. Prevents "agent did it, nobody reviewed". | Show board columns / Rules panel. |
| Builder cannot validate own work | `services/cards.py` blocks moving a card to `done` when actor is the builder (`self_validation_blocked`). | Separates "build" from "approve" (basic QA/governance control). | Mention rule and point to `test_stage_machine.py` / `cards.py`. |
| RBAC (human/agent + admin flag) | Roles checked in services; admin is `is_admin` human flag (`actors` model/schema), not separate role enum. | Clear permission model with minimal complexity; supports admin-only actions (invites) without role explosion. | Show `services/auth.py` invite checks + `RulesPanel.vue` explanation. |
| DB authority for identity | Token identity is checked against DB actor/user; role/token_version mismatches rejected (`app/api/deps.py`, `services/auth.py`). | Prevents stale/forged token claims from gaining access after role/password changes. | Open `app/api/deps.py` and explain "token claims are not trusted alone". |

## 3) AI / Chat / Runner Safety

| Topic | What it does | Why built this way | Presenter cue |
|---|---|---|---|
| Signed, single-use chat proposals | Chat write tools return signed proposals (`services/chat_proposals.py`, `chat_agent.py`); confirm endpoint executes only after explicit human confirmation and proposal checks. | Prevents prompt injection or model output from directly mutating system state. Human confirms the exact action/args. | In chat UI: show proposal confirm flow; in code show `chat_proposals.py`. |
| Proposal replay/argument binding | Proposal stores args hash + expiry; replay rejected; args mismatch rejected; used proposals return 409. | Stops replay attacks and tampering of confirmed payload. | Mention N-8 fix and `chat_proposals.py`. |
| Headless runner isolation (`git worktree`) | `app/worker/runner.py` creates temp worktree/branch, runs opencode there, never checks out caller branch. | Protects presenter/dev workspace and avoids dirty-checkout corruption. | Show runner code: worktree add/remove. |
| Runner fail-closed gates | Runner checks git exit codes, detects no-op changes, runs tests, commits only real work, moves to `checks` only on success. | Prevents fake/empty progress and broken code from advancing pipeline. | Show "no changes" and "tests failed" branches in runner. |
| Diff against start SHA | Changed files computed from `start_sha..HEAD`, not `HEAD~1..HEAD`. | Accurate evidence of what agent actually changed in this run. | Point to runner diff command. |

## 4) Auth / Security Engineering

| Topic | What it does | Why built this way | Presenter cue |
|---|---|---|---|
| Argon2id password hashing + dummy verify | Passwords hashed with Argon2 (`services/auth.py`); dummy verify used for missing user path. | Strong password hashing; reduces timing/user-enumeration side signals. | Open `services/auth.py` hash/verify/dummy verify. |
| JWT + `token_version` invalidation | JWT includes `tv`; DB stores `users.token_version`; password change increments version; old tokens rejected. | Immediate session invalidation after password change (stolen old token stops working). | Mention N-4 and show `deps.py` token_version check. |
| Failure-only login rate limit | Login limiter peeks before auth, counts failures, resets user key on success (`api/auth.py`, `rate_limit.py`). | Blocks brute-force without locking out legitimate successful logins. | Mention N-6 and show `rate_limit.py`/auth route. |
| Invisible-char sanitization + normalization | `_clean_text` rejects invisible/blank tricks (includes ZWSP/RTL marks/Braille blank `U+2800`), normalizes comparisons (`normalize_text`). | Prevents spoofing/empty-looking inputs and improves Persian/Arabic search consistency. | Show `schemas/cards.py` and `test_cards_crud.py` invisible-char cases. |
| Safe defaults / hardening | `APP_ENV` defaults to production in settings; production requires strong JWT secret; startup script sets dev for local; `/api/v1/health` trimmed in production. | Secure-by-default deployment posture without breaking local dev workflow. | Show `config.py`, `main.py`, `start-gantry.ps1`, `api/meta.py`. |
| CSP + vendored web assets | Web CSP headers in `main.py`; `/chat` loads local vendor assets (`app/web/vendor/*`) including Bootstrap Icons, marked, DOMPurify. | Reduces CDN/supply-chain risk and supports strict CSP (`'self'`). | Show `main.py` CSP and `app/web/chat/index.html`. |
| Invite onboarding | Admin-only one-time invite links; token hash stored; accept-invite creates account. | Safer onboarding than shared default passwords; no plaintext invite token stored. | Show `auth` endpoints and `docs/demo_queries.sql` invite status query. |

## 5) Data Integrity / Concurrency / Audit

| Topic | What it does | Why built this way | Presenter cue |
|---|---|---|---|
| PostgreSQL constraints/indexes | Migrations add FK/unique/check constraints and indexes (e.g., stage check, role checks, version check, invite uniqueness, audit indexes). | Enforce correctness at DB level, not only app level; improves query performance. | Show migration files and `docs/demo_queries.sql` query 8. |
| Atomic claim / race safety | Card claim uses atomic DB update conditions (and tests cover race). | Prevents two agents claiming same card simultaneously. | Mention "atomic claim" and `tests/test_cards_crud.py` race test. |
| Optimistic concurrency (`expected_version`) | Card updates can require expected version; stale version -> 409. | Prevents silent overwrite when two users edit same card. | Show schema field and conflict behavior. |
| Idempotent PRD breakdown | Breakdown dedupes by stable source/title logic and DB safeguards (`source_ref` uniqueness path / no duplicate cards). | Re-running breakdown should not create duplicate cards. | Show breakdown service and explain idempotency. |
| Dual audit trail | Structured JSON audit logger (`gantry.audit`) + DB `audit_log` records. | Real-time operational visibility + persistent queryable history. | Show `services/audit.py`, `api/deps.py` context vars, query 6 in DBeaver. |

## 6) Quality & CI

| Topic | What it does | Why built this way | Presenter cue |
|---|---|---|---|
| Automated tests | Pytest suite covers workflow, auth, RBAC, chat, runner, security, migrations/contracts (606 collected). | Regression safety for high-risk logic (permissions, workflow, security). | Run/mention `pytest -q` and show test folders. |
| GitHub Actions CI | `.github/workflows/ci.yml` runs backend (`pytest -q`, `pip-audit -r requirements.txt`) and frontend (`npm ci`, `npm audit --audit-level=high`, `npx vue-tsc -b`, `npm run build`). | Every push/PR gets same quality/security gate. | Show workflow file and GitHub Actions run. |
| Supply-chain checks | `pip-audit` and `npm audit --audit-level=high` in CI; frontend overrides pinned for vulnerable transitive deps. | Catches known vulnerable dependencies early. | Show `frontend/package.json` overrides and CI steps. |
