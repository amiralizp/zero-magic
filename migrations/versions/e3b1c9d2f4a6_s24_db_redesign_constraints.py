"""s24 db redesign constraints

Revision ID: e3b1c9d2f4a6
Revises: d007f827e746
Create Date: 2026-11-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e3b1c9d2f4a6"
down_revision: Union[str, Sequence[str], None] = "d007f827e746"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CARD_STAGES = ("spec", "ready", "building", "checks", "validation", "done")


def upgrade() -> None:
    # --- data cleanup before constraints ---
    op.execute(
        sa.text(
            "UPDATE cards SET stage = 'spec' "
            "WHERE stage IS NULL OR stage NOT IN ('spec','ready','building','checks','validation','done')"
        )
    )
    op.execute(sa.text("UPDATE cards SET version = 1 WHERE version IS NULL OR version < 1"))
    op.execute(sa.text("UPDATE cards SET acceptance_criteria = '[]'::jsonb WHERE acceptance_criteria IS NULL"))
    op.execute(sa.text("UPDATE cards SET out_of_scope = '[]'::jsonb WHERE out_of_scope IS NULL"))
    op.execute(sa.text("UPDATE cards SET depends_on = '[]'::jsonb WHERE depends_on IS NULL"))

    # --- additive columns for idempotent imports / board relation ---
    op.add_column("cards", sa.Column("board_id", sa.String(length=40), nullable=True))
    op.add_column("cards", sa.Column("source_ref", sa.String(length=120), nullable=True))

    # --- new normalized tables ---
    op.create_table(
        "boards",
        sa.Column("id", sa.String(length=40), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "runs",
        sa.Column("id", sa.String(length=40), primary_key=True, nullable=False),
        sa.Column("card_id", sa.String(length=40), nullable=False),
        sa.Column("actor_id", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("cost", sa.Numeric(10, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["card_id"], ["cards.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["actors.id"], ondelete="RESTRICT"),
    )

    op.create_table(
        "labels",
        sa.Column("id", sa.String(length=40), primary_key=True, nullable=False),
        sa.Column("board_id", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["board_id"], ["boards.id"], ondelete="RESTRICT"),
    )

    op.create_table(
        "card_labels",
        sa.Column("card_id", sa.String(length=40), nullable=False),
        sa.Column("label_id", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["card_id"], ["cards.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["label_id"], ["labels.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("card_id", "label_id", name="pk_card_labels"),
        sa.UniqueConstraint("card_id", "label_id", name="uq_card_labels_card_label"),
    )

    # --- indexes on all FKs ---
    op.create_index("ix_cards_board_id", "cards", ["board_id"])
    op.create_index("ix_cards_created_by", "cards", ["created_by"])
    op.create_index("ix_cards_prd_id", "cards", ["prd_id"])
    op.create_index("ix_cards_built_by", "cards", ["built_by"])
    op.create_index("ix_comments_author_id", "comments", ["author_id"])
    op.create_index("ix_prds_created_by", "prds", ["created_by"])
    op.create_index("ix_users_actor_id", "users", ["actor_id"])
    op.create_index("ix_runs_card_id", "runs", ["card_id"])
    op.create_index("ix_runs_actor_id", "runs", ["actor_id"])
    op.create_index("ix_labels_board_id", "labels", ["board_id"])
    op.create_index("ix_card_labels_label_id", "card_labels", ["label_id"])

    # --- constraints ---
    op.create_check_constraint(
        "ck_cards_stage_valid",
        "cards",
        "stage IN ('spec','ready','building','checks','validation','done')",
    )
    op.create_unique_constraint("uq_cards_board_source_ref", "cards", ["board_id", "source_ref"])
    op.create_foreign_key(
        "fk_cards_board_id_boards",
        "cards",
        "boards",
        ["board_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_cards_board_id_boards", "cards", type_="foreignkey")
    op.drop_constraint("uq_cards_board_source_ref", "cards", type_="unique")
    op.drop_constraint("ck_cards_stage_valid", "cards", type_="check")

    op.drop_index("ix_card_labels_label_id", table_name="card_labels")
    op.drop_index("ix_labels_board_id", table_name="labels")
    op.drop_index("ix_runs_actor_id", table_name="runs")
    op.drop_index("ix_runs_card_id", table_name="runs")
    op.drop_index("ix_users_actor_id", table_name="users")
    op.drop_index("ix_prds_created_by", table_name="prds")
    op.drop_index("ix_comments_author_id", table_name="comments")
    op.drop_index("ix_cards_built_by", table_name="cards")
    op.drop_index("ix_cards_prd_id", table_name="cards")
    op.drop_index("ix_cards_created_by", table_name="cards")
    op.drop_index("ix_cards_board_id", table_name="cards")

    op.drop_table("card_labels")
    op.drop_table("labels")
    op.drop_table("runs")
    op.drop_table("boards")

    op.drop_column("cards", "source_ref")
    op.drop_column("cards", "board_id")
