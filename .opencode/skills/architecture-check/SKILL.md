---
name: architecture-check
description: Validate Gantry layer boundaries and ADR compliance before merging structural changes.
---

# Architecture Check

Use when changing API, services, repositories, models, or LLM integration.

## Checks
- **Layer boundaries**: `app/api/` handles HTTP only; business rules in `app/services/`; persistence in `app/repositories/` and `app/models/`; schemas in `app/schemas/`.
- **Dependency direction**: API -> services -> repositories/models. No repository/DB imports in API modules except through deps/factory wiring.
- **LLM isolation**: only `app/llm.py` (or approved LLM adapter layer) calls external provider SDKs; services/API must not call providers directly.
- **ADR compliance**: read relevant `docs/adr/` and `docs/architecture.md`; do not violate recorded decisions.
- **Frontend boundary**: frontend uses generated client; no hand-written `fetch()` in `frontend/src`.

## How to run
- `git grep -n "from app.repositories\|SessionLocal\|select(" app/api`
- `git grep -n "openai\|groq\|anthropic" app | git grep -v "app/llm.py"`
- `git grep -rn "fetch(" frontend/src | git grep -v "src/client"`
- Run `pytest -q tests/test_architecture.py` and report violations with `file:line`.
