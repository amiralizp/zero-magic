"""PostgreSQL persistence for cards, comments, PRDs and the audit log.

Same method surface as ``InMemoryRepository``, so
services do not know which backend they talk to. Uses SQLAlchemy Core with
parameterised statements; no string formatting of values into SQL. The schema
is created by Alembic migrations (S10), not by this module.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from psycopg.types.json import Jsonb
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ..actors import SEED_ACTORS
from ..config import Settings
from ..records import CardRecord, CommentRecord, InviteRecord, PRDRecord, UserRecord
from ..repositories.errors import (
    RepositoryConflictError,
    RepositoryIntegrityError,
    RepositoryNotFoundError,
)
from ..schemas.actors import Actor, ActorRole
from ..schemas.cards import Stage


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _json(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return value
    if isinstance(value, (list, dict)):
        return Jsonb(value)
    return value


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            return []
        return list(parsed) if isinstance(parsed, list) else []
    return list(value)


_SCHEMA_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")

# Whitelists for identifiers used in f-strings (values stay parameterised).
_ALLOWED_TABLES = frozenset(
    {"cards", "comments", "prds", "actors", "audit_log", "users"}
)
_ALLOWED_COLUMNS = frozenset(
    {
        "id", "title", "goal", "acceptance_criteria", "out_of_scope", "stage",
        "assignee_id", "created_by", "prd_id", "created_at", "updated_at",
        "version", "built_by", "depends_on", "card_id", "author_id", "body",
        "event", "subject_id", "actor_id", "details",
        "username", "password_hash", "role", "created_at",
    }
)


def _validate_schema(name: str) -> None:
    if not _SCHEMA_RE.fullmatch(name):
        raise ValueError("invalid schema name")


def _validate_table(name: str) -> None:
    if name not in _ALLOWED_TABLES:
        raise ValueError(f"unknown table: {name!r}")


def _validate_column(name: str) -> None:
    if name not in _ALLOWED_COLUMNS:
        raise ValueError(f"unknown column: {name!r}")


class PostgresRepository:
    def __init__(self, settings: Settings, *, schema: str = "public") -> None:
        _validate_schema(schema)
        self._settings = settings
        self._schema = schema
        self._lock = threading.RLock()
        self._engine: Engine = create_engine(settings.database_url, pool_pre_ping=True)
        self.kind = "postgres"
        self._seed_actors()

    # -- helpers ---------------------------------------------------------

    def _conn(self):
        conn = self._engine.connect()
        # schema is validated in __init__; safe to interpolate as identifier.
        conn.execute(text(f'SET search_path TO "{self._schema}"'))
        return conn

    def _seed_actors(self) -> None:
        with self._conn() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM actors")).scalar()
            if count and count > 0:
                conn.commit()
                return
            for actor in SEED_ACTORS:
                conn.execute(
                    text(
                        "INSERT INTO actors (id, display_name, role, is_admin) VALUES (:id, :dn, :role, :is_admin) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {
                        "id": actor.id,
                        "dn": actor.display_name,
                        "role": actor.role.value,
                        "is_admin": bool(getattr(actor, "is_admin", False)),
                    },
                )
            conn.commit()

    # -- actors ----------------------------------------------------------

    def get_actor(self, actor_id: str | None) -> Actor | None:
        if actor_id is None:
            return None
        with self._conn() as conn:
            row = conn.execute(
                text("SELECT id, display_name, role, is_admin FROM actors WHERE id = :id"),
                {"id": actor_id},
            ).fetchone()
        if row is None:
            return None
        return Actor(id=row[0], display_name=row[1], role=ActorRole(row[2]), is_admin=bool(row[3]))

    def list_actors(self) -> list[Actor]:
        with self._conn() as conn:
            rows = conn.execute(
                text("SELECT id, display_name, role, is_admin FROM actors ORDER BY id")
            ).fetchall()
        return [Actor(id=r[0], display_name=r[1], role=ActorRole(r[2]), is_admin=bool(r[3])) for r in rows]

    def create_actor(self, *, actor_id: str, display_name: str, role: ActorRole, is_admin: bool = False) -> Actor:
        with self._conn() as conn:
            conn.execute(
                text(
                    "INSERT INTO actors (id, display_name, role, is_admin) VALUES (:id, :dn, :role, :is_admin)"
                ),
                {"id": actor_id, "dn": display_name, "role": role.value, "is_admin": bool(is_admin)},
            )
            conn.commit()
        actor = self.get_actor(actor_id)
        if actor is None:
            raise RuntimeError(f"actor {actor_id!r} vanished after insert")
        return actor

    # -- users -----------------------------------------------------------

    def create_user(
        self,
        *,
        username: str,
        password_hash: str,
        role: ActorRole,
        actor_id: str,
    ) -> UserRecord:
        user_id = f"usr_{secrets.token_hex(6)}"
        now = _utcnow()
        try:
            with self._conn() as conn:
                conn.execute(
                    text(
                        "INSERT INTO users (id, username, password_hash, role, actor_id, created_at, token_version) "
                        "VALUES (:id, :username, :password_hash, :role, :actor_id, :created_at, :token_version)"
                    ),
                    {
                        "id": user_id,
                        "username": username,
                        "password_hash": password_hash,
                        "role": role.value,
                        "actor_id": actor_id,
                        "created_at": now,
                        "token_version": 1,
                    },
                )
                conn.commit()
        except Exception as exc:
            from sqlalchemy.exc import IntegrityError

            if isinstance(exc, IntegrityError):
                raise RepositoryIntegrityError(
                    "duplicate username or unknown actor"
                ) from exc
            raise
        user = self.get_user_by_username(username)
        if user is None:
            raise RuntimeError(f"user {username!r} vanished after insert")
        return user

    def get_user_by_username(self, username: str) -> UserRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                text(
                    "SELECT id, username, password_hash, role, actor_id, created_at, token_version "
                    "FROM users WHERE username = :username"
                ),
                {"username": username},
            ).fetchone()
        return None if row is None else self._user(row)

    def get_user_by_actor_id(self, actor_id: str) -> UserRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                text(
                    "SELECT id, username, password_hash, role, actor_id, created_at, token_version "
                    "FROM users WHERE actor_id = :actor_id"
                ),
                {"actor_id": actor_id},
            ).fetchone()
        return None if row is None else self._user(row)

    def list_users(self) -> list[UserRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                text(
                    "SELECT id, username, password_hash, role, actor_id, created_at, token_version "
                    "FROM users ORDER BY username"
                )
            ).fetchall()
        return [self._user(row) for row in rows]

    def update_user_password(self, actor_id: str, password_hash: str) -> UserRecord | None:
        with self._conn() as conn:
            conn.execute(
                text(
                    "UPDATE users SET password_hash = :ph, token_version = token_version + 1 "
                    "WHERE actor_id = :aid"
                ),
                {"ph": password_hash, "aid": actor_id},
            )
            conn.commit()
        return self.get_user_by_actor_id(actor_id)

    # -- invites ---------------------------------------------------------

    def create_invite(
        self,
        *,
        token_hash: str,
        role: ActorRole,
        is_admin: bool,
        created_by: str,
        expires_at: datetime,
    ) -> InviteRecord:
        invite_id = self._new_id("inv", "invites")
        now = _utcnow()
        with self._conn() as conn:
            conn.execute(
                text(
                    "INSERT INTO invites (id, token_hash, role, is_admin, created_by, expires_at, used_at, used_by, created_at) "
                    "VALUES (:id, :token_hash, :role, :is_admin, :created_by, :expires_at, NULL, NULL, :created_at)"
                ),
                {
                    "id": invite_id,
                    "token_hash": token_hash,
                    "role": role.value,
                    "is_admin": bool(is_admin),
                    "created_by": created_by,
                    "expires_at": expires_at,
                    "created_at": now,
                },
            )
            conn.commit()
        inv = self.get_invite_by_token_hash(token_hash)
        if inv is None:
            raise RuntimeError("invite vanished after insert")
        return inv

    def get_invite_by_token_hash(self, token_hash: str) -> InviteRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                text(
                    "SELECT id, token_hash, role, is_admin, created_by, expires_at, used_at, used_by, created_at "
                    "FROM invites WHERE token_hash = :th"
                ),
                {"th": token_hash},
            ).fetchone()
        return None if row is None else self._invite(row)

    def mark_invite_used(self, invite_id: str, *, used_by: str, used_at: datetime) -> InviteRecord | None:
        with self._conn() as conn:
            res = conn.execute(
                text("UPDATE invites SET used_at = :ua, used_by = :ub WHERE id = :id AND used_at IS NULL"),
                {"ua": used_at, "ub": used_by, "id": invite_id},
            )
            conn.commit()
            if res.rowcount == 0:
                # either not found or already used
                existing = conn.execute(
                    text("SELECT id FROM invites WHERE id = :id"), {"id": invite_id}
                ).fetchone()
                if existing is None:
                    return None
                return self._get_invite_by_id(invite_id)
        return self._get_invite_by_id(invite_id)

    def _get_invite_by_id(self, invite_id: str) -> InviteRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                text(
                    "SELECT id, token_hash, role, is_admin, created_by, expires_at, used_at, used_by, created_at "
                    "FROM invites WHERE id = :id"
                ),
                {"id": invite_id},
            ).fetchone()
        return None if row is None else self._invite(row)

    def accept_invite(
        self,
        *,
        token_hash: str,
        username: str,
        display_name: str,
        password_hash: str,
        now: datetime,
    ) -> tuple[InviteRecord, UserRecord]:
        with self._conn() as conn:
            inv_row = conn.execute(
                text(
                    "SELECT id, token_hash, role, is_admin, created_by, expires_at, used_at, used_by, created_at "
                    "FROM invites WHERE token_hash = :th FOR UPDATE"
                ),
                {"th": token_hash},
            ).fetchone()
            if inv_row is None:
                raise RepositoryNotFoundError("invite not found")
            inv = self._invite(inv_row)
            if inv.used_at is not None:
                raise RepositoryIntegrityError("invite used")
            if inv.expires_at <= now:
                raise RepositoryIntegrityError("invite expired")
            existing_user = conn.execute(text("SELECT 1 FROM users WHERE username = :u"), {"u": username}).fetchone()
            if existing_user is not None:
                raise RepositoryIntegrityError("username taken")
            actor_id = f"{inv.role.value}:{username}"
            existing_actor = conn.execute(text("SELECT 1 FROM actors WHERE id = :id"), {"id": actor_id}).fetchone()
            if existing_actor is not None:
                raise RepositoryIntegrityError("actor exists")
            conn.execute(
                text("INSERT INTO actors (id, display_name, role, is_admin) VALUES (:id, :dn, :role, :is_admin)"),
                {"id": actor_id, "dn": display_name, "role": inv.role.value, "is_admin": bool(inv.is_admin)},
            )
            user_id = self._new_id("usr", "users")
            conn.execute(
                text(
                    "INSERT INTO users (id, username, password_hash, role, actor_id, created_at, token_version) "
                    "VALUES (:id, :username, :password_hash, :role, :actor_id, :created_at, :token_version)"
                ),
                {
                    "id": user_id,
                    "username": username,
                    "password_hash": password_hash,
                    "role": inv.role.value,
                    "actor_id": actor_id,
                    "created_at": now,
                    "token_version": 1,
                },
            )
            conn.execute(
                text("UPDATE invites SET used_at = :ua, used_by = :ub WHERE id = :id AND used_at IS NULL"),
                {"ua": now, "ub": actor_id, "id": inv.id},
            )
            conn.commit()
        updated_inv = self._get_invite_by_id(inv.id)
        user = self.get_user_by_username(username)
        if updated_inv is None or user is None:
            raise RuntimeError("invite acceptance state missing")
        return updated_inv, user

    # -- cards -----------------------------------------------------------

    def _new_id(self, prefix: str, table: str, col: str = "id") -> str:
        _validate_table(table)
        _validate_column(col)
        for _ in range(5):
            candidate = f"{prefix}_{__import__('secrets').token_hex(5)}"
            with self._conn() as conn:
                exists = conn.execute(
                    text(f"SELECT 1 FROM {table} WHERE {col} = :c"), {"c": candidate}
                ).fetchone()
            if not exists:
                return candidate
        raise RuntimeError(f"could not allocate a {prefix} id")

    def create_card(
        self,
        *,
        title: str,
        goal: str,
        acceptance_criteria: list[str],
        out_of_scope: list[str],
        created_by: str,
        assignee_id: str | None = None,
        prd_id: str | None = None,
        depends_on: list[str] | None = None,
        board_id: str | None = None,
        source_ref: str | None = None,
    ) -> CardRecord:
        card_id = self._new_id("card", "cards")
        now = _utcnow()
        params = {
            "id": card_id,
            "title": title,
            "goal": goal,
            "ac": _json(acceptance_criteria),
            "os": _json(out_of_scope),
            "stage": Stage.SPEC.value,
            "assignee": assignee_id,
            "created_by": created_by,
            "prd_id": prd_id,
            "created_at": now,
            "updated_at": now,
            "depends_on": _json(depends_on or []),
            "board_id": board_id,
            "source_ref": source_ref,
        }
        insert_sql = (
            "INSERT INTO cards (id, title, goal, acceptance_criteria, out_of_scope, "
            "stage, assignee_id, created_by, prd_id, created_at, updated_at, "
            "version, built_by, depends_on, board_id, source_ref) "
            "VALUES (:id, :title, :goal, :ac, :os, :stage, :assignee, :created_by, "
            ":prd_id, :created_at, :updated_at, 1, NULL, :depends_on, :board_id, :source_ref)"
        )
        conflict_sql = ""
        if source_ref is not None:
            if board_id is None:
                conflict_sql = " ON CONFLICT (source_ref) WHERE board_id IS NULL DO NOTHING"
            else:
                conflict_sql = " ON CONFLICT (board_id, source_ref) DO NOTHING"
        returning = (
            " RETURNING id, title, goal, acceptance_criteria, out_of_scope, stage, "
            "assignee_id, created_by, prd_id, created_at, updated_at, version, built_by, depends_on, board_id, source_ref"
        )
        try:
            with self._conn() as conn:
                row = conn.execute(text(insert_sql + conflict_sql + returning), params).fetchone()
                if row is None:
                    # Idempotent conflict: return existing card for same natural key.
                    if board_id is None:
                        existing = conn.execute(
                            text(
                                "SELECT id, title, goal, acceptance_criteria, out_of_scope, stage, "
                                "assignee_id, created_by, prd_id, created_at, updated_at, version, built_by, depends_on, board_id, source_ref "
                                "FROM cards WHERE board_id IS NULL AND source_ref = :source_ref"
                            ),
                            {"source_ref": source_ref},
                        ).fetchone()
                    else:
                        existing = conn.execute(
                            text(
                                "SELECT id, title, goal, acceptance_criteria, out_of_scope, stage, "
                                "assignee_id, created_by, prd_id, created_at, updated_at, version, built_by, depends_on, board_id, source_ref "
                                "FROM cards WHERE board_id = :board_id AND source_ref = :source_ref"
                            ),
                            {"board_id": board_id, "source_ref": source_ref},
                        ).fetchone()
                    conn.commit()
                    if existing is None:
                        raise RuntimeError("conflicting card vanished after idempotent insert")
                    return self._card(existing)
                conn.commit()
        except Exception as exc:
            from sqlalchemy.exc import IntegrityError

            if isinstance(exc, IntegrityError):
                raise RepositoryIntegrityError(
                    "referenced id does not exist"
                ) from exc
            raise
        self.audit("card.created", card_id, created_by)
        return self._card(row)

    def get_card(self, card_id: str) -> CardRecord | None:
        with self._conn() as conn:
            _validate_table("cards")
            row = conn.execute(
                text(
                    "SELECT id, title, goal, acceptance_criteria, out_of_scope, stage, "
                    "assignee_id, created_by, prd_id, created_at, updated_at, version, "
                    "built_by, depends_on, board_id, source_ref FROM cards WHERE id = :id"
                ),
                {"id": card_id},
            ).fetchone()
        if row is None:
            return None
        return self._card(row)

    @staticmethod
    def _norm_search(text: str) -> str:
        return text.translate(
            str.maketrans({"ك": "ک", "ي": "ی", "ى": "ی", "\u200c": "", "\u0640": ""})
        ).casefold()

    def list_cards(
        self,
        *,
        stage: Stage | None = None,
        assignee_id: str | None = None,
        query: str | None = None,
    ) -> list[CardRecord]:
        sql = (
            "SELECT id, title, goal, acceptance_criteria, out_of_scope, stage, "
            "assignee_id, created_by, prd_id, created_at, updated_at, version, "
            "built_by, depends_on, board_id, source_ref FROM cards"
        )
        params: dict[str, Any] = {}
        clauses: list[str] = []
        if stage is not None:
            clauses.append("stage = :stage")
            params["stage"] = stage.value
        if assignee_id is not None:
            clauses.append("assignee_id = :assignee_id")
            params["assignee_id"] = assignee_id
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at, id"
        with self._conn() as conn:
            rows = conn.execute(text(sql), params).fetchall()
        items = [self._card(row) for row in rows]
        if query:
            needle = self._norm_search(query.strip())
            if needle:
                items = [
                    card
                    for card in items
                    if needle in self._norm_search(card.title)
                    or needle in self._norm_search(card.goal)
                    or any(needle in self._norm_search(item) for item in card.acceptance_criteria)
                ]
        return items

    def update_card(
        self,
        card_id: str,
        *,
        actor_id: str | None = None,
        expected_version: int | None = None,
        **changes: object,
    ) -> CardRecord:
        columns = {
            "title": "title",
            "goal": "goal",
            "acceptance_criteria": "acceptance_criteria",
            "out_of_scope": "out_of_scope",
            "stage": "stage",
            "assignee_id": "assignee_id",
            "built_by": "built_by",
            "depends_on": "depends_on",
        }
        assignments: list[str] = []
        params: dict[str, Any] = {"card_id": card_id}
        for key, value in changes.items():
            column = columns.get(key)
            if column is None:
                raise ValueError(f"unknown card field {key!r}")
            _validate_column(column)
            if key in {"acceptance_criteria", "out_of_scope", "depends_on"}:
                if not isinstance(value, list):
                    raise ValueError(f"{column} must be a list")
                params[key] = _json(value)
            elif key == "stage":
                params[key] = value.value if isinstance(value, Stage) else str(value)
            else:
                params[key] = value
            assignments.append(f"{column} = :{key}")
        if not assignments:
            raise ValueError("nothing to update")
        assignments.append("updated_at = :updated_at")
        assignments.append("version = version + 1")
        params["updated_at"] = _utcnow()
        if expected_version is not None:
            params["expected_version"] = expected_version
        _validate_table("cards")
        where = "id = :card_id"
        if expected_version is not None:
            where += " AND version = :expected_version"
        sql = f"UPDATE cards SET {', '.join(assignments)} WHERE {where}"
        try:
            with self._conn() as conn:
                result = conn.execute(text(sql), params)
                if result.rowcount == 0:
                    row = conn.execute(
                        text("SELECT version FROM cards WHERE id = :card_id"),
                        {"card_id": card_id},
                    ).fetchone()
                    if row is None:
                        conn.rollback()
                        raise RepositoryNotFoundError(f"card {card_id!r} does not exist")
                    actual = int(row[0])
                    conn.rollback()
                    raise RepositoryConflictError(
                        "version conflict",
                        details={"expected": expected_version, "actual": actual},
                    )
                conn.commit()
        except (RepositoryNotFoundError, RepositoryConflictError):
            raise
        except Exception as exc:
            from sqlalchemy.exc import IntegrityError

            if isinstance(exc, IntegrityError):
                raise RepositoryIntegrityError(
                    "referenced id does not exist"
                ) from exc
            raise
        self.audit("card.updated", card_id, actor_id)
        record = self.get_card(card_id)
        if record is None:
            raise RepositoryNotFoundError(f"card {card_id!r} does not exist")
        return record

    def claim_card(self, card_id: str, *, actor_id: str) -> CardRecord | None:
        now = _utcnow()
        with self._conn() as conn:
            row = conn.execute(
                text(
                    "UPDATE cards SET stage = :stage, assignee_id = :actor_id, "
                    "built_by = :actor_id, updated_at = :updated_at, version = version + 1 "
                    "WHERE id = :card_id AND stage = :ready_stage AND (assignee_id IS NULL OR assignee_id = :actor_id) "
                    "RETURNING id, title, goal, acceptance_criteria, out_of_scope, stage, "
                    "assignee_id, created_by, prd_id, created_at, updated_at, version, built_by, depends_on, board_id, source_ref"
                ),
                {
                    "stage": Stage.BUILDING.value,
                    "actor_id": actor_id,
                    "updated_at": now,
                    "card_id": card_id,
                    "ready_stage": Stage.READY.value,
                },
            ).fetchone()
            if row is not None:
                conn.commit()
                self.audit("card.claimed", card_id, actor_id)
                return self._card(row)

            exists = conn.execute(
                text("SELECT 1 FROM cards WHERE id = :card_id"),
                {"card_id": card_id},
            ).fetchone()
        if exists is None:
            raise RepositoryNotFoundError(f"card {card_id!r} does not exist")
        return None

    def delete_card(self, card_id: str) -> CardRecord | None:
        record = self.get_card(card_id)
        if record is None:
            return None
        with self._conn() as conn:
            # comments cascade via FK ON DELETE CASCADE
            _validate_table("cards")
            conn.execute(text("DELETE FROM cards WHERE id = :id"), {"id": card_id})
            conn.commit()
        return record

    # -- comments -------------------------------------------------------

    def create_comment(self, card_id: str, author_id: str, body: str) -> CommentRecord:
        comment_id = f"cmt_{secrets.token_hex(5)}"
        now = _utcnow()
        try:
            with self._conn() as conn:
                conn.execute(
                    text(
                        "INSERT INTO comments (id, card_id, author_id, body, created_at) "
                        "VALUES (:id, :card_id, :author_id, :body, :created_at)"
                    ),
                    {
                        "id": comment_id,
                        "card_id": card_id,
                        "author_id": author_id,
                        "body": body,
                        "created_at": now,
                    },
                )
                conn.commit()
        except Exception as exc:
            from sqlalchemy.exc import IntegrityError

            if isinstance(exc, IntegrityError):
                raise RepositoryIntegrityError(
                    "referenced id does not exist"
                ) from exc
            raise
        self.audit("comment.created", card_id, author_id, {"comment_id": comment_id})
        return CommentRecord(
            id=comment_id,
            card_id=card_id,
            author_id=author_id,
            body=body,
            created_at=now,
        )

    def list_comments(self, card_id: str) -> list[CommentRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                text(
                    "SELECT id, card_id, author_id, body, created_at FROM comments "
                    "WHERE card_id = :card_id ORDER BY created_at, id"
                ),
                {"card_id": card_id},
            ).fetchall()
        return [
            CommentRecord(
                id=r[0],
                card_id=r[1],
                author_id=r[2],
                body=r[3],
                created_at=_aware(r[4]),
            )
            for r in rows
        ]

    # -- PRDs -----------------------------------------------------------

    def create_prd(self, *, title: str, body: str, created_by: str) -> PRDRecord:
        prd_id = f"prd_{secrets.token_hex(5)}"
        now = _utcnow()
        with self._conn() as conn:
            conn.execute(
                text(
                    "INSERT INTO prds (id, title, body, created_by, created_at) "
                    "VALUES (:id, :title, :body, :created_by, :created_at)"
                ),
                {
                    "id": prd_id,
                    "title": title,
                    "body": body,
                    "created_by": created_by,
                    "created_at": now,
                },
            )
            conn.commit()
        self.audit("prd.created", prd_id, created_by)
        record = self.get_prd(prd_id)
        if record is None:
            raise RuntimeError(f"PRD {prd_id} vanished after insert")
        return record

    def get_prd(self, prd_id: str) -> PRDRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                text("SELECT id, title, body, created_by, created_at FROM prds WHERE id = :id"),
                {"id": prd_id},
            ).fetchone()
        if row is None:
            return None
        return PRDRecord(
            id=row[0],
            title=row[1],
            body=row[2],
            created_by=row[3],
            created_at=_aware(row[4]),
        )

    def list_prds(self) -> list[PRDRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                text(
                    "SELECT id, title, body, created_by, created_at FROM prds "
                    "ORDER BY created_at DESC, id DESC"
                )
            ).fetchall()
        return [
            PRDRecord(
                id=r[0],
                title=r[1],
                body=r[2],
                created_by=r[3],
                created_at=_aware(r[4]),
            )
            for r in rows
        ]

    @property
    def audit_log(self) -> list[dict[str, object]]:
        with self._conn() as conn:
            rows = conn.execute(
                text("SELECT event, subject_id, actor_id, created_at, details FROM audit_log ORDER BY id")
            ).fetchall()
        result: list[dict[str, object]] = []
        for r in rows:
            details = r[4]
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except (ValueError, TypeError):
                    pass
            result.append(
                {
                    "event": r[0],
                    "subject_id": r[1],
                    "actor_id": r[2],
                    "at": _aware(r[3]).isoformat() if isinstance(r[3], datetime) else str(r[3]),
                    "extra": details if details is not None else {},
                }
            )
        return result

    # -- audit ----------------------------------------------------------

    def audit(
        self,
        event: str,
        subject_id: str,
        actor_id: str | None,
        extra: dict[str, object] | None = None,
    ) -> None:
        details = json.dumps(extra, sort_keys=True, default=str, ensure_ascii=False) if extra else None
        with self._conn() as conn:
            conn.execute(
                text(
                    "INSERT INTO audit_log (event, subject_id, actor_id, created_at, details) "
                    "VALUES (:event, :subject_id, :actor_id, :created_at, :details)"
                ),
                {
                    "event": event,
                    "subject_id": subject_id,
                    "actor_id": actor_id,
                    "created_at": _utcnow(),
                    "details": details,
                },
            )
            conn.commit()

    # -- mapping --------------------------------------------------------

    @staticmethod
    def _user(row: Any) -> UserRecord:
        return UserRecord(
            id=row[0],
            username=row[1],
            password_hash=row[2],
            role=ActorRole(row[3]),
            actor_id=row[4],
            created_at=_aware(row[5]),
            token_version=int(row[6]) if len(row) > 6 and row[6] is not None else 1,
        )

    @staticmethod
    def _invite(row: Any) -> InviteRecord:
        return InviteRecord(
            id=row[0],
            token_hash=row[1],
            role=ActorRole(row[2]),
            is_admin=bool(row[3]),
            created_by=row[4],
            expires_at=_aware(row[5]),
            used_at=_aware(row[6]) if row[6] is not None else None,
            used_by=row[7],
            created_at=_aware(row[8]),
        )

    @staticmethod
    def _card(row: Any) -> CardRecord:
        # row may be a tuple-like Row; board_id/source_ref are optional tail columns
        board_id = row[14] if len(row) > 14 else None
        source_ref = row[15] if len(row) > 15 else None
        return CardRecord(
            id=row[0],
            title=row[1],
            goal=row[2],
            acceptance_criteria=_list(row[3]),
            out_of_scope=_list(row[4]),
            stage=Stage(row[5]),
            assignee_id=row[6],
            created_by=row[7],
            prd_id=row[8],
            created_at=_aware(row[9]),
            updated_at=_aware(row[10]),
            version=row[11],
            built_by=row[12],
            depends_on=_list(row[13]),
            board_id=board_id,
            source_ref=source_ref,
        )
