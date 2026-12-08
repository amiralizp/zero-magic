---
name: present-gantry
description: Present the Gantry (zero-magic) project end-to-end in Persian with grounded technical evidence, live demo cues, and Q&A defense.
---

# Present Gantry (ارائه Gantry)

Use this skill when the user asks to present Gantry/zero-magic to a professor or client, rehearse a demo, do a short executive pitch, or defend technical/security decisions.

## Modes (choose by user request)
- **Full (0-to-100):** Run Acts 1-6 in order.
- **Quick (5-minute executive):** Act 1 (problem/value) + Act 2 (workflow/UI) + Act 5 (security/quality proof) + closing.
- **Deep dive:** Focus on one section (architecture, DB, security, AI/runner, frontend, CI) using `architecture-and-justifications.md`.
- **Q&A defense:** Answer questions using `qa-defense-bank.md` with short answer + technical proof + honest scope.
- **Full Report Mode (`حالت گزارش جامع معماری و OWASP 10`):** Produce one continuous, structured executive+technical report (no pauses between acts) covering: Project Overview, Layered Architecture & Module Justifications, Workflow/Data Integrity, Full `A01–A10` OWASP Top 10:2025 table, and Quality/CI verification. Ground every claim in repo evidence and use `owasp-top10-report.md` as the OWASP source.

## Visual Companion (slide deck)
- Open `docs/presentation/index.html` in a browser before presenting (self-contained, offline, RTL, light/dark toggle, keyboard navigation).
- Use the slide deck as the visual anchor; use this skill/references for spoken detail and defense.
- Keep slide speaker notes and chat answers aligned: "What to say / Why we built it this way / Presenter cue".
- In chat, when answering complex architectural or security Q&A, include a compact ASCII or Mermaid diagram to make the flow/structure obvious (keep it grounded in real modules).

## Grounding Rules (non-negotiable)
- Never invent features, numbers, or claims. Verify against real files before stating specifics.
- Primary evidence: `README.md`, `docs/architecture.md`, `docs/demo_queries.sql`, `docs/presentation/index.html`, `.opencode/skills/present-gantry/owasp-top10-report.md`, `app/`, `frontend/`, `migrations/versions/`, `tests/`, `.github/workflows/ci.yml`, `scripts/start-gantry.ps1`.
- If a fact is not verified, say so plainly and check the file.
- Never show or reference secrets/credentials (env files, credential text files, tokens, passwords, API keys).

## Delivery Rules (Persian, professional, stress-free)
- Speak in clear, natural Persian; keep technical terms in English when standard (FastAPI, RBAC, JWT, Alembic, CI, CSP, etc.).
- For every step/section use this structure:
  1. **What to say (چه بگوییم):** plain, confident explanation (2-5 short sentences).
  2. **Why we built it this way (چرا این‌طور ساختیم):** engineering justification.
  3. **Presenter cue (نشانه اجرا):** what to show now (screen/file/command/query) or "فقط توضیح شفاهی".
- Keep it simple first, then technical. Avoid jargon without a one-line meaning.
- Be honest about scope/next steps (e.g., Redis for multi-instance rate limit, containerization, full production hardening).

## Interactive Pacing
- After each act, pause and show progress: `[ایستگاه X از 6]`.
- Ask: "ادامه بدم به ایستگاه بعدی، یا روی همین بخش سوال/جزئیات بیشتری می‌خواید؟"
- If the user is nervous or asks "what next?", give the next 1-2 sentences to say and the next click/file only.

## Act Plan (Full 0-to-100)
1. **Problem & Value:** Gantry as a human-in-the-loop agentic development funnel; why control/traceability matters.
2. **Live Product Walkthrough:** login/RBAC, board stages, PRD + AI breakdown, AI chat proposal confirm, rules/meta panel, themes/RTL.
3. **Architecture & Engineering:** layered backend, repository pattern, frontend structure, worker, chat proposal signing.
4. **Data & DB Proof:** PostgreSQL/Alembic/migrations/constraints/indexes, `docs/demo_queries.sql`, DBeaver ERD and live queries.
5. **Security, Quality, CI:** OWASP controls, auth/RBAC hardening, audit logging, tests, `pip-audit`/`npm audit`, GitHub Actions.
6. **Scale & Close:** what is production-ready now, honest limits/next steps, crisp final summary.

## References
- `docs/presentation/index.html` — visual slide deck (6 acts, inline SVG diagrams, speaker notes, offline).
- `architecture-and-justifications.md` — module-by-module "what/why" map (grounded in code).
- `owasp-top10-report.md` — full OWASP Top 10:2025 (A01–A10) report with controls, evidence, and honest scope.
- `live-demo-runbook.md` — pre-flight, 6-act live demo script, fallback plan.
- `qa-defense-bank.md` — professor/client Q&A with short answer, proof, honest scope.
