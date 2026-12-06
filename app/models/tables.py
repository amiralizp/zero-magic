"""Normalized SQLModel tables and constraints."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


CARD_STAGES = ("spec", "ready", "building", "checks", "validation", "done")


class Board(SQLModel, table=True):
    __tablename__ = "boards"

    id: str = Field(primary_key=True, max_length=40)
    name: str = Field(max_length=120, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )


class Actor(SQLModel, table=True):
    __tablename__ = "actors"

    id: str = Field(primary_key=True, max_length=80)
    display_name: str = Field(max_length=120, nullable=False)
    role: str = Field(max_length=20, nullable=False)
    is_admin: bool = Field(default=False, nullable=False)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: str = Field(primary_key=True, max_length=40)
    username: str = Field(max_length=80, nullable=False, index=True, unique=True)
    password_hash: str = Field(nullable=False)
    role: str = Field(max_length=20, nullable=False)
    actor_id: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )
    token_version: int = Field(default=1, nullable=False)


class PRD(SQLModel, table=True):
    __tablename__ = "prds"

    id: str = Field(primary_key=True, max_length=40)
    title: str = Field(max_length=120, nullable=False)
    body: str = Field(nullable=False)
    created_by: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )


class Card(SQLModel, table=True):
    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('spec','ready','building','checks','validation','done')",
            name="ck_cards_stage_valid",
        ),
        UniqueConstraint("board_id", "source_ref", name="uq_cards_board_source_ref"),
    )

    id: str = Field(primary_key=True, max_length=40)
    board_id: Optional[str] = Field(
        default=None,
        sa_column=Column(String(40), ForeignKey("boards.id", ondelete="RESTRICT"), nullable=True, index=True),
    )
    title: str = Field(max_length=80, nullable=False)
    goal: str = Field(max_length=400, nullable=False)
    acceptance_criteria: str = Field(nullable=False, default="[]")
    out_of_scope: str = Field(nullable=False, default="[]")
    stage: str = Field(max_length=20, nullable=False)
    assignee_id: Optional[str] = Field(
        default=None,
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=True, index=True),
    )
    created_by: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    prd_id: Optional[str] = Field(
        default=None,
        sa_column=Column(String(40), ForeignKey("prds.id", ondelete="RESTRICT"), nullable=True, index=True),
    )
    source_ref: Optional[str] = Field(default=None, max_length=120)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )
    updated_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )
    version: int = Field(default=1, nullable=False)
    built_by: Optional[str] = Field(
        default=None,
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=True, index=True),
    )
    depends_on: str = Field(nullable=False, default="[]")


class Comment(SQLModel, table=True):
    __tablename__ = "comments"

    id: str = Field(primary_key=True, max_length=40)
    card_id: str = Field(
        sa_column=Column(String(40), ForeignKey("cards.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    author_id: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    body: str = Field(max_length=2000, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )


class Run(SQLModel, table=True):
    __tablename__ = "runs"

    id: str = Field(primary_key=True, max_length=40)
    card_id: str = Field(
        sa_column=Column(String(40), ForeignKey("cards.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    actor_id: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    status: str = Field(max_length=30, nullable=False)
    cost: Decimal = Field(default=Decimal("0.0000"), sa_column=Column(Numeric(10, 4), nullable=False))
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )


class Label(SQLModel, table=True):
    __tablename__ = "labels"

    id: str = Field(primary_key=True, max_length=40)
    board_id: str = Field(
        sa_column=Column(String(40), ForeignKey("boards.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    name: str = Field(max_length=80, nullable=False)


class CardLabel(SQLModel, table=True):
    __tablename__ = "card_labels"
    __table_args__ = (UniqueConstraint("card_id", "label_id", name="uq_card_labels_card_label"),)

    card_id: str = Field(
        sa_column=Column(String(40), ForeignKey("cards.id", ondelete="RESTRICT"), primary_key=True, nullable=False)
    )
    label_id: str = Field(
        sa_column=Column(String(40), ForeignKey("labels.id", ondelete="RESTRICT"), primary_key=True, nullable=False)
    )


class Invite(SQLModel, table=True):
    __tablename__ = "invites"

    id: str = Field(primary_key=True, max_length=40)
    token_hash: str = Field(max_length=64, nullable=False, index=True, unique=True)
    role: str = Field(max_length=20, nullable=False)
    is_admin: bool = Field(default=False, nullable=False)
    created_by: str = Field(
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=False, index=True)
    )
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    used_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    used_by: Optional[str] = Field(
        default=None,
        sa_column=Column(String(80), ForeignKey("actors.id", ondelete="RESTRICT"), nullable=True, index=True),
    )
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    event: str = Field(max_length=80, nullable=False)
    subject_id: str = Field(max_length=80, nullable=False)
    actor_id: Optional[str] = Field(default=None, max_length=80)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=utcnow)
    )
    details: Optional[str] = Field(default=None)
