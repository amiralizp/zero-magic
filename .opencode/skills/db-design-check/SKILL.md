---
name: db-design-check
description: Audit SQLModel/Alembic database design for integrity, indexes, and query safety.
---

# DB Design Check

Use when changing `app/models/`, migrations, repositories, or query-heavy services.

## Checks
- **Normalization**: separate entities/tables, no repeated structured data in columns.
- **Constraints**: PK/FK, `NOT NULL`, `CHECK`, `UNIQUE` where domain requires it.
- **FK behavior/indexes**: explicit `ondelete` (prefer `RESTRICT` where appropriate); indexes on FK/filter/join columns.
- **Types**: timezone-aware UTC datetimes; `Decimal`/`Numeric(10,4)` for money/cost; enums/checks for closed stages.
- **Migrations**: Alembic revision has upgrade/downgrade; constraint names explicit; data cleanup before tightening constraints.
- **N+1 queries**: avoid per-row queries in loops; use joins/eager loading/batching.

## How to run
- Inspect `app/models/tables.py` and latest `migrations/versions/*.py`.
- `git grep -n "ForeignKey\|index=True\|UniqueConstraint\|CheckConstraint" app/models migrations`
- Run `pytest -q tests/test_migrations.py tests/test_architecture.py`.
- Report `file:line`, risk, and migration-safe fix.
