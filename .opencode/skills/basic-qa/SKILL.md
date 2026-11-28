---
name: basic-qa
description: Run 12 edge-case QA families against the Gantry API before claiming a change is safe.
---

# Basic QA

Use when testing API behavior for regressions or risky input handling.

## Checklist (12 families)
1. **Empty/missing**: required fields omitted, empty strings, empty arrays.
2. **Zero-width/invisible**: U+200B/U+200C/U+FEFF/tatweel-only values.
3. **Boundary limits**: min/max lengths, max items, overlong payloads.
4. **Wrong types**: string for int, array for string, null where forbidden.
5. **Injection**: SQL/prompt/XSS payloads; verify parameterized/sanitized handling.
6. **Persian/RTL**: Arabic/Persian chars, case/yeh/kaf variants, `dir="auto"` text.
7. **401 unauthorized**: missing/invalid/expired token.
8. **403 forbidden**: role not allowed (agent/human boundaries).
9. **404 not found**: missing resources, wrong IDs.
10. **409 conflict**: illegal transitions, version conflicts, duplicate/claim races.
11. **429 rate limit**: login/chat/breakdown throttling behavior.
12. **Double-submit/idempotency**: repeated create/transition/claim requests.

## How to run
- Add/target pytest cases in `tests/` for the affected endpoint.
- Run: `pytest -q tests/<target>.py` then `pytest -q`.
- Report: case, expected status/code, actual result, and fix.
