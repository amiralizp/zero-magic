# Gantry

Gantry is an agentic development funnel. Work moves along a fixed, auditable path so humans keep control of approvals while agents do the build work.

## 1) Overview & Workflow

Gantry tracks work as cards that move through a fixed stage machine:

**PRD → Spec → Ready → Building → Checks → Validation → Done**

- **PRD breakdown:** humans create PRDs and can run AI-assisted breakdown to generate draft cards in `Spec`.
- **Rules / meta panel:** the UI shows live stage rules, allowed transitions, human-only transitions, limits, and known actors.
- **AI chat assistant:** the assistant can read board context and propose actions; write actions are returned as signed confirmation proposals and execute only after explicit human confirmation through the same backend rules as the UI/API.
- **Board UI:** Kanban board with card details, comments, assignment/claim, transitions, PRD panel, rules panel, and Persian RTL interface.

## 2) Tech Stack

- **Backend:** FastAPI, PostgreSQL, SQLAlchemy/SQLModel, Alembic migrations, Pydantic schemas, pytest.
- **Frontend:** Vue 3, PrimeVue 4 (open-source), Tailwind CSS 4, Pinia, Vue Router, custom Gantry branding, RTL Persian (Vazirmatn), and 3 themes (Light, Dark, Reading).
- **AI / Chat:** OpenAI-compatible chat endpoint. The default config is provider-agnostic; Gemini-compatible endpoints/models can be configured (for example `gemini-3.5-flash-lite` or `gemini-3-flash-preview`) via `.env`.

## 3) Quick Start

### One-click (Windows)

Double-click `start-gantry.bat` (or run it from PowerShell).

What it does (`scripts/start-gantry.ps1`):
- checks `.venv` and `npm`
- installs `frontend/node_modules` if missing
- loads `.env` into the process environment (no secret output)
- runs `alembic upgrade head` automatically when `DATABASE_URL` is set
- starts backend and frontend and opens the UI

Default local URLs:
- Frontend: `http://127.0.0.1:5173`
- Backend API: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/api/v1/health`
- OpenAPI docs (non-production): `http://127.0.0.1:8000/docs`

### Manual startup

Backend:

```powershell
cd zero-magic
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# configure .env first
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Frontend:

```powershell
cd zero-magic/frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

### `.env` configuration (placeholders only)

Create a local `.env` (do not commit real secrets). Common settings:

| Variable | Example / placeholder | Purpose |
|---|---|---|
| `APP_ENV` | `production` | Environment mode (`development` / `production`). Defaults to `production` (requires a strong `JWT_SECRET`); set `development` for local runs. |
| `DATABASE_URL` | `postgresql+psycopg://user:password@localhost:5432/gantry` | PostgreSQL connection. Empty uses in-memory store (dev/tests only). |
| `JWT_SECRET` | `replace-with-at-least-32-random-characters` | JWT signing secret (required; must be strong in production). |
| `TOKEN_TTL_SECONDS` | `3600` | Access token lifetime (seconds). |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | CORS/frontend origin. |
| `CHAT_API_KEY` | `your-provider-api-key` | OpenAI-compatible chat provider key. |
| `CHAT_BASE_URL` | `https://your-openai-compatible-endpoint/v1` | Chat completions base URL. |
| `CHAT_MODELS_URL` | `https://your-openai-compatible-endpoint/v1/models` | Optional model-list URL (if provider separates it). |
| `CHAT_MODEL` | `gemini-3.5-flash-lite` | Default chat model. |
| `CHAT_ALLOWED_MODELS` | `gemini-3.5-flash-lite,gemini-3-flash-preview` | Allowlisted chat models. |
| `CHAT_PROVIDER` | `Gemini` | Display/provider label for chat. |
| `CHAT_MAX_TOKENS_CAP` | `2048` | Server-side max tokens cap for chat. |
| `CHAT_RATE_LIMIT` | `20` | Per-actor chat rate limit. |
| `CHAT_RATE_WINDOW_SECONDS` | `60` | Chat rate-limit window. |
| `LOGIN_RATE_LIMIT` | `5` | Login attempts per username+IP window. |
| `LOGIN_RATE_WINDOW_SECONDS` | `60` | Login rate-limit window. |
| `LOGIN_IP_RATE_LIMIT` | `30` | Login attempts per IP window. |
| `LOGIN_IP_RATE_WINDOW_SECONDS` | `60` | Login IP window. |

## 4) Roles, RBAC & Production Security

### Roles

- **`human`**: can create/edit cards and PRDs, run PRD breakdown, comment, assign/claim as allowed, and perform human-only transitions.
- **`agent`**: can comment and perform allowed non-human transitions; cannot perform human-only transitions and cannot act on cards assigned to another agent.
- **`is_admin` (system admin):** a human user with admin flag (`is_admin=true`) who also has admin-only management capabilities (e.g., invite creation). Admin is not a separate role enum; it is an admin flag on a human actor.

Key rules enforced by backend services:
- Human-only transitions are enforced (including final approval to `Done`).
- No self-validation: the actor who built a card cannot validate/mark it done.
- Agent assignment lock: if a card is assigned, only the assigned agent can move it as agent.

### Seeded development accounts vs production

- **Development/local:** seeded actors include `human:ada`, `human:grace`, `human:linus` (and agent actors). Local bootstrap behavior is for development convenience.
- **Production (`APP_ENV=production`, default):** the app fails fast on missing/weak `JWT_SECRET` and does not auto-seed demo accounts/default passwords. Use migrations and admin-managed invite onboarding.
- **Dev credential file:** when running in development without a database, the app may write `gantry-credentials.txt` in the working directory for local bootstrap convenience; treat it as sensitive and delete it after first use (never commit it).

### Auth & onboarding endpoints

- `POST /api/v1/auth/login` - login (token)
- `GET /api/v1/auth/me` - current user identity (includes `role` and `is_admin`)
- `POST /api/v1/auth/change-password` - change own password (authenticated users)
- `POST /api/v1/auth/invites` - create one-time invite link (**admin-only**)
- `POST /api/v1/auth/accept-invite` - accept invite and create account (public)
- Frontend invite activation page: `/invite/:token`

## 5) Automated Agent Worker (Phase 2B)

Run the worker loop to poll for `ready` cards assigned to an agent actor and execute them through the runner:

```powershell
cd zero-magic
.\.venv\Scripts\python.exe -m app.worker --once
# or continuous polling
.\.venv\Scripts\python.exe -m app.worker --interval-seconds 10
```

Notes:
- The worker only picks up cards in `ready` stage whose assignee is an `agent` actor. Unassigned/human-assigned/non-ready cards are ignored.
- Assigning an agent is a human action (the trigger for unattended execution); the backend enforces this.
- The runner executes in an isolated `git worktree`, scans card fields for prompt-injection before invoking `opencode`, enforces timeout/turn/cost guardrails, and keeps cards in `building` on failure.
- Optional GitHub publishing (trusted post-test step): when configured, the runner pushes `card/<id>` and opens a PR after tests pass, then moves the card to `checks`. The GitHub token is never passed to `opencode`/`pytest` subprocesses.

Runner/worker env vars:

| Variable | Example / default | Purpose |
|---|---|---|
| `RUNNER_TIMEOUT_SECONDS` | `300` | Max wall-clock time for runner subprocess steps. |
| `RUNNER_MAX_TURNS` | `20` | Runner turn cap (passed to opencode + metadata fail-closed). |
| `RUNNER_MAX_COST_USD` | `1.0` | Runner cost cap (best-effort + metadata fail-closed). |
| `RUNNER_AGENT_API_KEY` | *(empty)* | Optional dedicated agent credential exposed only as `OPENCODE_API_KEY` (never server secrets). |
| `RUNNER_POLL_INTERVAL_SECONDS` | `10` | Worker poll interval for continuous mode. |
| `RUNNER_GITHUB_TOKEN` | *(empty)* | Optional repo-scoped token used only by trusted post-test push/PR step (never passed to agent/tests). |
| `RUNNER_GITHUB_REPO` | `owner/repo` | Target repo for runner PR publishing. |
| `RUNNER_GITHUB_BASE_BRANCH` | `main` | PR base branch. |
| `RUNNER_GITHUB_API_BASE` | `https://api.github.com` | GitHub API base (useful for tests/mocks). |

## 6) Testing & Verification

Backend tests:

```powershell
cd zero-magic
.\.venv\Scripts\python.exe -m pytest -q
```

Frontend build:

```powershell
cd zero-magic/frontend
npm run build
```

Useful local checks:
- `.\.venv\Scripts\python.exe -m alembic upgrade head`
- `http://127.0.0.1:8000/api/v1/health`
- `http://127.0.0.1:8000/docs` (non-production)