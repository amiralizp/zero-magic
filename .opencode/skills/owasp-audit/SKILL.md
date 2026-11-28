---
name: owasp-audit
description: Audit Gantry backend and frontend against OWASP Top 10:2025 and report concrete findings.
---

# OWASP Audit

Use for security reviews, auth/input/output changes, or before release.

## OWASP Top 10:2025 checks
- **A01 Access Control**: service-layer authz, role checks, ID ownership, no IDOR.
- **A02 Misconfiguration**: CORS, debug/docs exposure, security headers, env defaults.
- **A03 Supply Chain**: pinned deps, no unverified CDN/SRI; review generated frontend deps.
- **A04 Crypto/Secrets**: Argon2/JWT secret handling, no secrets in logs/responses.
- **A05 Injection**: parameterized SQL, prompt-injection neutralization, no `v-html`.
- **A06 Insecure Design**: human confirmation for risky writes, rate limits, safe defaults.
- **A07 Authentication**: token validation, expiry, login throttling, generic errors.
- **A08 Integrity**: migrations/reviewed deps, no untrusted deserialization.
- **A09 Logging**: structured audit logs, actor/token/action/timestamp, no secrets.
- **A10 Fail-Closed Errors**: uniform envelopes, no stack/SQL/path leakage.

## How to run
- Inspect diff: `git diff --name-only`; review touched files and related tests.
- Run targeted tests: `pytest -q tests/test_security.py tests/test_audit_logging.py`.
- Report findings as `file:line`, OWASP ID, severity, evidence, fix.
