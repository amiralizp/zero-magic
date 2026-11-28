"""Structured JSON audit logging for mutating actions (OWASP A09)."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("gantry.audit")

current_token_id: ContextVar[str | None] = ContextVar("current_token_id", default=None)
current_actor_id: ContextVar[str | None] = ContextVar("current_actor_id", default=None)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def emit(
    *,
    actor_id: str | None = None,
    token_id: str | None = None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    if actor_id is None:
        actor_id = current_actor_id.get()
    if token_id is None:
        token_id = current_token_id.get()
    payload = {
        "actor_id": actor_id,
        "token_id": token_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "timestamp": _iso_now(),
        "before": before,
        "after": after,
    }
    logger.info(json.dumps(payload, separators=(",", ":"), default=str))
