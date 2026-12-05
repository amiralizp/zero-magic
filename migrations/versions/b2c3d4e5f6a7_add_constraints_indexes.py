"""add db constraints and indexes

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-05 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_check(bind, table: str, name: str) -> bool:
    inspector = sa.inspect(bind)
    checks = inspector.get_check_constraints(table)
    return any(c.get("name") == name for c in checks)


def _has_unique(bind, table: str, name: str) -> bool:
    inspector = sa.inspect(bind)
    uniques = inspector.get_unique_constraints(table)
    return any(u.get("name") == name for u in uniques)


def _has_index(bind, table: str, name: str) -> bool:
    inspector = sa.inspect(bind)
    indexes = inspector.get_indexes(table)
    return any(i.get("name") == name for i in indexes)


def upgrade() -> None:
    bind = op.get_bind()

    if not _has_check(bind, "actors", "ck_actors_role"):
        op.create_check_constraint(
            "ck_actors_role",
            "actors",
            "role IN ('human', 'agent')",
        )

    if not _has_check(bind, "invites", "ck_invites_role"):
        op.create_check_constraint(
            "ck_invites_role",
            "invites",
            "role IN ('human', 'agent')",
        )

    if not _has_check(bind, "runs", "ck_runs_status"):
        op.create_check_constraint(
            "ck_runs_status",
            "runs",
            "status IN ('running', 'succeeded', 'failed', 'cancelled')",
        )

    if not _has_check(bind, "cards", "ck_cards_version_positive"):
        op.create_check_constraint(
            "ck_cards_version_positive",
            "cards",
            "version >= 1",
        )

    if not _has_unique(bind, "labels", "uq_labels_board_name"):
        op.create_unique_constraint("uq_labels_board_name", "labels", ["board_id", "name"])

    if not _has_index(bind, "audit_log", "ix_audit_log_actor_id"):
        op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])

    if not _has_index(bind, "audit_log", "ix_audit_log_subject_id"):
        op.create_index("ix_audit_log_subject_id", "audit_log", ["subject_id"])

    # Supports idempotent breakdown inserts when board_id is NULL.
    if not _has_index(bind, "cards", "uq_cards_source_ref_null_board"):
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cards_source_ref_null_board "
            "ON cards (source_ref) WHERE board_id IS NULL"
        )


def downgrade() -> None:
    bind = op.get_bind()

    if _has_index(bind, "cards", "uq_cards_source_ref_null_board"):
        op.drop_index("uq_cards_source_ref_null_board", table_name="cards")

    if _has_index(bind, "audit_log", "ix_audit_log_subject_id"):
        op.drop_index("ix_audit_log_subject_id", table_name="audit_log")
    if _has_index(bind, "audit_log", "ix_audit_log_actor_id"):
        op.drop_index("ix_audit_log_actor_id", table_name="audit_log")

    if _has_unique(bind, "labels", "uq_labels_board_name"):
        op.drop_constraint("uq_labels_board_name", "labels", type_="unique")

    if _has_check(bind, "cards", "ck_cards_version_positive"):
        op.drop_constraint("ck_cards_version_positive", "cards", type_="check")
    if _has_check(bind, "runs", "ck_runs_status"):
        op.drop_constraint("ck_runs_status", "runs", type_="check")
    if _has_check(bind, "invites", "ck_invites_role"):
        op.drop_constraint("ck_invites_role", "invites", type_="check")
    if _has_check(bind, "actors", "ck_actors_role"):
        op.drop_constraint("ck_actors_role", "actors", type_="check")
