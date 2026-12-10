# Runner Threat Model (Phase 2A guardrails)

Scope: `app/worker/runner.py` (`run_card`) executing an agent-assigned `ready` card via `opencode` in an isolated Git worktree, plus the optional trusted post-test publisher (push + PR creation) and `app/worker/loop.py` polling worker. This document covers the current MVP runner guardrails and known residual risks.

## Trust boundaries

- **Trusted (server-side):** Gantry API/services, auth/RBAC, audit store, runner configuration (`app/config.py`), repository state.
- **Untrusted:** card fields (`title`, `goal`, `acceptance_criteria`, `out_of_scope`), PRD/card content authored by users/agents, model output, changed files produced by the agent, and any tool output observed by the agent.
- **Execution boundary:** runner spawns subprocesses (`git`, `opencode`, `pytest`) on the host. Subprocess environment and working directory are security-relevant.

## Threats and mitigations

### 1. Secret exfiltration (`JWT_SECRET`, `DATABASE_URL`, API keys)
- **Risk:** agent subprocess reads inherited server environment and exfiltrates secrets (or uses them to access systems/JWT-sign as server).
- **Mitigations:**
  - `build_agent_env()` builds a strict allowlist env (minimal OS/runtime vars only) and passes it explicitly as `env=...` to `opencode`, `git`, and `pytest` subprocesses.
  - Server secrets are never passed: `JWT_SECRET`, `DATABASE_URL`, `GANTRY_TEST_DATABASE_URL`, `CHAT_API_KEY`, `OPENROUTER_API_KEY` are blocked/omitted.
  - Optional agent credential is scoped via dedicated `RUNNER_AGENT_API_KEY` only (exposed as `OPENCODE_API_KEY` when configured); no human/server JWT signing secrets are exposed.
  - `RUNNER_GITHUB_TOKEN` (repo-scoped publish token) is confined to the trusted post-test publisher step (git push + GitHub PR API). It is never included in `build_agent_env()`, never passed to `opencode`/`pytest`, never embedded in git remote URLs/.git/config, and is redacted from captured errors/comments.
- **Residual risk:** any secret intentionally placed in allowlisted vars or committed to repo files can still leak. A compromised repo or git credential helper could still expose publish credentials outside Gantry's process model.

### 2. Prompt injection via card fields
- **Risk:** malicious instructions in card text steer the agent to ignore policy, exfiltrate data, or perform unsafe actions.
- **Mitigations:**
  - Runner scans `title`, `goal`, `acceptance_criteria`, and `out_of_scope` with `app.ai.safety.scan_injection()` before building/running the prompt.
  - On detection, runner fails closed: does **not** invoke `opencode`, keeps card in `building`, and posts a guardrail comment with detected labels only (no secret/raw sensitive dump).
  - Prompt frames card content as untrusted data inside `<untrusted_card_data>` delimiters and instructs the agent not to follow instructions inside it.
- **Residual risk:** heuristic scan can miss novel injections; prompt framing is defense-in-depth, not a hard sandbox.

### 3. Runaway execution / infinite loops
- **Risk:** agent hangs or loops, consuming worker time and local resources.
- **Mitigations:**
  - `subprocess.run(..., timeout=runner_timeout_seconds)` for `opencode` and `pytest` (default 300s, configurable, bounded >= 1).
  - `runner_max_turns` (default 20) is passed to `opencode` (`--max-turns`) and enforced fail-closed when structured run metadata reports turns over cap.
  - Timeout path fails closed, keeps card in `building`, and posts an error comment.
- **Residual risk:** if `opencode` ignores `--max-turns` and emits no usable metadata, wall-clock timeout is the backstop; local CPU/disk exhaustion within timeout is still possible.

### 4. Cost exhaustion
- **Risk:** unbounded model/tool usage burns API budget.
- **Mitigations:**
  - `runner_max_cost_usd` (default 1.00 USD, configurable, bounded > 0) is passed to `opencode` (`--max-cost`) when supported.
  - Runner validates structured usage metadata (`cost_usd`/`total_cost_usd`/`cost`) when present and fails closed with a clear comment if budget is exceeded.
- **Residual risk:** cost enforcement depends on runner/opencode reporting accurate usage; provider-side delayed billing or unsupported cost reporting may limit precision. A hard provider-side budget is still recommended.

### 5. Repo/working-tree corruption & no-op false completion
- **Risk:** agent mutates caller checkout, corrupts main workspace, or claims success without changes.
- **Mitigations:**
  - Runner creates an isolated `git worktree` on `card/<id>` from `HEAD` and runs agent/tests inside that worktree.
  - No caller-branch checkout is performed by the runner.
  - Runner fails closed when `git status --porcelain` is empty (no file changes) and posts a comment.
  - Runner runs project tests (`pytest -q`) in the worktree; test failures keep card in `building` with error comment.
  - Worktree is cleaned up in `finally` (best effort).
- **Residual risk:** agent can still produce harmful but passing changes; human review and checks-stage validation remain required.

### 6. Privilege escalation (agent self-validating/merging to Done)
- **Risk:** agent bypasses human approval and moves work to `checks`/`validation`/`done` or merges code.
- **Mitigations:**
  - Runner uses service-layer transitions (`card_service.transition_card/claim_card/add_comment`) which enforce RBAC and legal transitions.
  - Agent runner only claims and may move `ready/building -> checks` via existing rules; human-only transitions remain enforced by services (`checks -> validation`, `validation -> done`).
  - Runner uses scoped actor identity (assigned agent actor) and never receives server JWT signing secret.
  - Runner does not merge/deploy. When GitHub publishing is configured, it may push a `card/<id>` branch and open a PR as a trusted post-test publisher step (after tests pass), but it never merges PRs or moves cards to `validation`/`done`.
- **Residual risk:** compromised service logic or misconfigured roles could weaken enforcement; architecture/authorization tests should stay in CI. A repo-scoped publish token can still create/update PRs on the configured repository, so it must be least-privilege and rotated.

### 7. Host execution residual risk (`pytest`/commands run on host)
- **Risk:** tests or agent-generated code execute arbitrary commands on the host with user-level permissions.
- **Mitigations (current):**
  - Isolated worktree limits accidental mutation of caller checkout.
  - Minimal env allowlist removes server secrets from subprocess environment.
  - Timeout and fail-closed status/comments reduce silent runaway behavior.
- **Known residual risk (explicit):** **Host execution is not a sandbox.** Running `pytest` (and agent commands) on the host can still read accessible local files, use network, consume resources, or damage the user environment within OS permissions.
- **Planned hardening:** run agent/test execution inside a containerized sandbox (Docker) with least-privilege filesystem mounts, no host secrets, network egress controls, and resource limits.

## Validation / tests

Guardrail-focused tests live in `tests/test_runner_guardrails.py` and existing runner tests in `tests/test_runner.py` / `tests/test_worker_runner.py`:
- env isolation (no secret leakage to subprocess env)
- prompt-injection scan blocks before `opencode` invocation
- untrusted card-data prompt framing
- turn cap fail-closed
- cost cap fail-closed
- timeout/no-change fail-closed behavior

Phase 2B worker/publish tests live in `tests/test_worker_loop.py` and `tests/test_runner_publish.py`:
- worker poll selection (`ready` + agent-assigned only)
- push + PR happy path (mocked git push + GitHub API), PR URL/comment/checks transition
- GitHub token isolation from `opencode`/`pytest` env and token redaction on publish errors
- publish failure fail-closed (push/API error keeps card in `building`)
