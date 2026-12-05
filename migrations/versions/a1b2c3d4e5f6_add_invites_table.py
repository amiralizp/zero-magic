"""add invites table

Revision ID: a1b2c3d4e5f6
Revises: f1a2b3c4d5e6
Create Date: 2026-12-04 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "invites" not in inspector.get_table_names():
        op.create_table(
            "invites",
            sa.Column("id", sa.String(length=40), primary_key=True, nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.String(length=80), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("used_by", sa.String(length=80), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
            sa.ForeignKeyConstraint(["created_by"], ["actors.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["used_by"], ["actors.id"], ondelete="RESTRICT"),
        )
        op.create_index("ix_invites_token_hash", "invites", ["token_hash"], unique=True)
        op.create_index("ix_invites_created_by", "invites", ["created_by"])
        op.create_index("ix_invites_used_by", "invites", ["used_by"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "invites" in inspector.get_table_names():
        op.drop_index("ix_invites_used_by", table_name="invites")
        op.drop_index("ix_invites_created_by", table_name="invites")
        op.drop_index("ix_invites_token_hash", table_name="invites")
        op.drop_table("invites")
