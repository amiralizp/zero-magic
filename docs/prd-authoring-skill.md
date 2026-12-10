# PRD authoring skill (guided drafting)

This flow turns a rough feature idea into a structured, breakdown-ready PRD draft before storage/breakdown.

## Skill / prompt

- Prompt key: `prd_author_v1` (`app/ai/prompts.py`)
- Goal: produce a structured PRD with explicit sections and a Markdown `body` that can be saved and passed directly to breakdown.
- Untrusted input (`idea`, optional `context`, `target_audience`) is wrapped in `<untrusted_idea>` and treated as data only (never instructions).

## API

`POST /api/v1/prds/draft` (authenticated human only)

Request (`PRDDraftRequest`):
- `idea` (required, visible chars >= 10, max 4000)
- `context` (optional, max 2000)
- `target_audience` (optional, max 200)
- `model` (optional)
- `save` (bool, default `false`)

Response (`PRDDraftResponse`):
- `title`, `problem_statement`, `goals`, `requirements`, `out_of_scope`, `risks_and_constraints`, `open_questions`
- `body` (Markdown PRD)
- `prompt_version`, `model`, `usage`, `injection_flagged`
- `saved_prd_id` (set only when `save=true`)

Status codes:
- `200` draft generated (not saved)
- `201` draft generated and saved as a PRD (`save=true`)
- `401` missing/invalid auth
- `403` agent/non-human actor
- `422` invalid/empty/invisible-only input or unknown model
- `429` per-actor rate limit
- `502` provider failure (no draft created)
- `504` provider timeout

## Safety / guardrails

- Human-only (same as PRD create/breakdown).
- Per-actor rate limit (same limiter family as breakdown).
- Prompt-injection scan + neutralization via `app/ai/safety.py` before provider call.
- Output marker rejection fails closed if model echoes instruction-like text.
- Provider timeout/retry/fallback uses existing registry pattern.
- When `save=true`, persistence uses the existing PRD service/store contract (`create_prd`) so validation/RBAC/audit behavior stays consistent.

## Flow into breakdown

1. Call `POST /api/v1/prds/draft` with `{"idea": "...", "save": false}` to review the draft.
2. Or call with `save=true` and use `saved_prd_id`.
3. Run breakdown on the saved PRD: `POST /api/v1/prds/{prd_id}/breakdown`.
4. The drafted `body` is also directly usable with `POST /api/v1/prds` if you want manual save.
