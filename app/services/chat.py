"""Chat policy: preconditions and error mapping, framework-free.

This module owns the chat-specific rules (missing key and upstream status ->
hint mapping) so the router only handles HTTP and SSE framing. Identity comes
from a signed token, never from the request body. It imports nothing from
FastAPI, Starlette or httpx (ADR 0007).
"""

from __future__ import annotations

from ..config import Settings
import json
import re

from ..domain_errors import AppError


def require_chat_key(settings: Settings) -> None:
    """Raise if the chat provider key is not configured."""
    if not settings.chat_api_key:
        raise AppError(
            status_code=401,
            code="missing_chat_key",
            message=f"CHAT_API_KEY for {settings.chat_provider} is not configured.",
        )


def key_hint(settings: Settings) -> str:
    return (
        f"{settings.chat_provider} rejected the API key. Check CHAT_API_KEY in .env "
        "and restart the server."
    )


def blocked_hint(settings: Settings) -> str:
    return (
        f"{settings.chat_provider} answered 403 Forbidden. That is often a network "
        "block rather than a bad key. Try a VPN, or set HTTPS_PROXY in .env, then "
        "restart the server."
    )


def _safe_upstream_detail(detail: str | None) -> str | None:
    if not detail:
        return None
    raw = detail.strip()
    if not raw:
        return None
    msg = None
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                m = err.get("message")
                if isinstance(m, str) and m.strip():
                    msg = m.strip()
            if msg is None:
                m = payload.get("message")
                if isinstance(m, str) and m.strip():
                    msg = m.strip()
    except Exception:
        pass
    if msg is None:
        # Don't leak arbitrary/unparsed upstream bodies; only surface structured messages.
        return None
    msg = re.sub(r"oc_sk_[A-Za-z0-9_\-]+", "oc_sk_<redacted>", msg)
    msg = re.sub(r"Bearer\s+\S+", "Bearer <redacted>", msg, flags=re.I)
    msg = re.sub(r"sk-[A-Za-z0-9_\-]+", "sk-<redacted>", msg)
    msg = " ".join(msg.split())
    return msg[:300]


def upstream_hint(settings: Settings, status: int, detail: str | None = None) -> str | None:
    """Return a user-facing hint for a known upstream status, else None."""
    safe_detail = _safe_upstream_detail(detail)
    if status == 401:
        return (
            f"{settings.chat_provider} rejected the API key. Check CHAT_API_KEY in .env "
            "and restart the server."
        )
    if status == 403:
        base = (
            f"{settings.chat_provider} answered 403 Forbidden. That is often a network "
            "block rather than a bad key. Try a VPN, or set HTTPS_PROXY in .env, then "
            "restart the server."
        )
        return f"{base} Upstream detail: {safe_detail}" if safe_detail else base
    if status == 402:
        base = (
            f"{settings.chat_provider} refused the request because the account has no "
            "remaining balance. Top up the account, then try again."
        )
        return f"{base} Upstream detail: {safe_detail}" if safe_detail else base
    if status == 429:
        base = f"{settings.chat_provider} rate-limited this request (HTTP 429)."
        if safe_detail:
            return f"{base} {safe_detail}"
        return f"{base} Please try again later or check your provider quota."
    if safe_detail:
        return f"chat_upstream_error: {settings.chat_provider} upstream request failed. {safe_detail}"
    return None
