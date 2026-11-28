"""SQLModel table definitions for the Gantry database.

These models define the normalized schema and constraints. The runtime
repositories remain the primary data-access path for now; the models make the
target schema explicit and support Alembic/SQLModel metadata.
"""

from .tables import (
    Actor,
    AuditLog,
    Board,
    Card,
    CardLabel,
    Comment,
    Label,
    PRD,
    Run,
    User,
)

__all__ = [
    "Actor",
    "AuditLog",
    "Board",
    "Card",
    "CardLabel",
    "Comment",
    "Label",
    "PRD",
    "Run",
    "User",
]
