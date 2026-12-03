"""add is_admin to actors

Revision ID: f1a2b3c4d5e6
Revises: e3b1c9d2f4a6
Create Date: 2026-12-04 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "e3b1c9d2f4a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("actors")}
    if "is_admin" not in columns:
        op.add_column(
            "actors",
            sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    # Seeded admin designation (safe no-op if actor missing).
    op.execute(sa.text("UPDATE actors SET is_admin = TRUE WHERE id = 'human:ada'"))
    op.execute(sa.text("UPDATE actors SET is_admin = FALSE WHERE is_admin IS NULL"))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("actors")}
    if "is_admin" in columns:
        op.drop_column("actors", "is_admin")
