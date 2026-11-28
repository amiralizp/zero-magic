# S27 Skills Verification

Each skill was verified by temporarily planting one realistic defect, running the skill's checks, confirming detection, and reverting the defect.

| Skill | Planted defect | Check applied | Caught? | Evidence | Reverted |
|---|---|---|---|---|---|
| `basic-qa` | Removed invisible/zero-width rejection in `app/schemas/cards.py:_clean_text` (accepted U+200B/ZWJ/ZWNJ/FEFF-only input). | `pytest -q tests/test_cards_crud.py -k invisible tests/test_prds.py -k invisible` | Yes | `test_invisible_only_text_is_rejected_and_persian_half_space_preserved` failed with `assert 201 == 422` (invisible title accepted). | Yes (`git checkout -- app/schemas/cards.py`) |
| `owasp-audit` | Logged raw JWT in `app/services/auth.py` login success (`gantry.auth` logger emitted `issued token=<jwt>`). | `pytest -q tests/test_security.py tests/test_audit_logging.py` (skill-targeted security/audit tests) | Yes | `tests/test_audit_logging.py::test_no_secrets_in_emitted_logs` failed: raw JWT found in captured logs. | Yes (`git checkout -- app/services/auth.py`) |
| `architecture-check` | Added layer violation import `from ..repositories.memory import InMemoryRepository` in `app/api/cards.py`. | Skill grep: `git grep -n "from app.repositories\|from ..repositories\|SessionLocal\|select(" app/api`; `pytest -q tests/test_architecture.py` | Yes | Grep showed `app/api/cards.py:10` bad import; `test_architecture_imports` failed with "HTTP imports repository/store (app.repositories.memory)". | Yes (`git checkout -- app/api/cards.py`) |
| `db-design-check` | Removed `index=True` from `Comment.card_id` FK in `app/models/tables.py`. | Skill inspection: `git grep -n "cards.id" app/models/tables.py`; `pytest -q tests/test_migrations.py tests/test_architecture.py` | Yes (inspection) | Grep showed `Comment.card_id` FK line lacked `index=True` while `Run.card_id` retained it; migration/architecture tests passed, confirming this class of issue needs audit inspection. | Yes (`git checkout -- app/models/tables.py`) |

## Post-verification

After reverting all planted defects, the working tree contained only intended S27 files (skills + docs). Full `pytest -q` was run before commit.