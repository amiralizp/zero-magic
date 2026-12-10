"""Application factory.

``uvicorn app.main:app`` uses the module-level app. Tests call ``create_app``
with their own settings and provider overrides, so limits and failures can be
exercised without touching environment variables.
"""

from __future__ import annotations

import os
import secrets
import sys
import uuid
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .actors import SEED_ACTORS
from .ai.providers.base import BreakdownProvider
from .ai.registry import ProviderRegistry, build_providers
from .api import assignment, auth, cards, chat, comments, meta, prds, search
from .config import Settings
from .repositories.factory import Repository, build_repository
from .errors import install_error_handlers
from .rate_limit import SlidingWindowLimiter
from .services import audit as audit_svc
from .services.auth import bootstrap_users
from .services.chat_proposals import UsedProposalStore

WEB_DIR = Path(__file__).resolve().parent / "web"


def create_app(
    *,
    settings: Settings | None = None,
    store: Repository | None = None,
    provider_overrides: Mapping[str, BreakdownProvider] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    audit_svc.configure()
    if settings.environment == "production":
        secret = settings.jwt_secret.strip()
        lowered = secret.lower()
        weak = (
            len(secret) < 32
            or secret == "replace-with-at-least-32-random-characters"
            or lowered.startswith(("replace-with", "change_me", "changeme"))
            or len(set(secret)) < 8
        )
        if weak:
            raise RuntimeError(
                "APP_ENV=production requires a strong JWT_SECRET (>=32 chars, not a dev default)."
            )
    store = store or build_repository(settings)

    if (
        settings.environment in {"local", "development"}
        and not settings.database_url.strip()
        and "pytest" not in sys.modules
        and not os.environ.get("PYTEST_CURRENT_TEST")
    ):
        passwords = {actor.id: secrets.token_urlsafe(24) for actor in SEED_ACTORS}
        created = bootstrap_users(store, passwords=passwords)
        if created:
            credentials_path = Path("gantry-credentials.txt")
            lines = ["username\tpassword\trole\tactor_id"]
            for user in created:
                lines.append(
                    f"{user.username}\t{passwords[user.actor_id]}\t{user.role.value}\t{user.actor_id}"
                )
            credentials_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    providers = build_providers(settings)
    if provider_overrides:
        providers.update(provider_overrides)
    registry = ProviderRegistry(
        providers,
        primary=settings.primary_model,
        fallback=settings.fallback_model,
    )

    docs_enabled = settings.environment in {"local", "development"}
    app = FastAPI(
        title=settings.app_name,
        version=settings.api_version,
        description=(
            "The agentic development funnel, weeks 1-3: cards, comments, "
            "assignment, the stage machine, and PRD-to-cards breakdown with evals."
        ),
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = settings
    app.state.store = store
    app.state.registry = registry
    app.state.limiter = SlidingWindowLimiter(
        limit=settings.breakdown_rate_limit,
        window_seconds=settings.breakdown_rate_window_seconds,
    )
    # Login gets two in-memory counters: per client IP and per username+IP.
    # Both must pass so one host cannot lock out the same username from another
    # host. Failed and successful attempts both count (limiter has no peek).
    app.state.login_ip_limiter = SlidingWindowLimiter(
        limit=settings.login_ip_rate_limit,
        window_seconds=settings.login_ip_rate_window_seconds,
    )
    app.state.login_limiter = SlidingWindowLimiter(
        limit=settings.login_rate_limit,
        window_seconds=settings.login_rate_window_seconds,
    )
    app.state.chat_limiter = SlidingWindowLimiter(
        limit=settings.chat_rate_limit,
        window_seconds=settings.chat_rate_window_seconds,
    )
    app.state.chat_proposals = UsedProposalStore()

    install_error_handlers(app)
    frontend_origins = {settings.frontend_origin}
    if "localhost" in settings.frontend_origin:
        frontend_origins.add(settings.frontend_origin.replace("localhost", "127.0.0.1"))
    if "127.0.0.1" in settings.frontend_origin:
        frontend_origins.add(settings.frontend_origin.replace("127.0.0.1", "localhost"))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(frontend_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "X-Request-Id"],
        expose_headers=["Retry-After", "X-Request-Id"],
    )

    @app.middleware("http")
    async def request_id(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming = request.headers.get("X-Request-Id")
        request_id = incoming[:64] if incoming else uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        if response.status_code == 429:
            audit_svc.emit(
                actor_id=getattr(request.state, "actor_id", None),
                token_id=getattr(request.state, "token_id", None),
                action="rate_limited",
                resource_type="http",
                resource_id=request.url.path,
                after={"status": 429},
            )
        return response

    @app.middleware("http")
    async def web_security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        path = request.url.path
        is_web = path in {"/console", "/chat"} or path.startswith("/console/assets/") or path.startswith("/chat/assets/")
        if is_web:
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "font-src 'self' data:; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
            )
        return response

    app.include_router(meta.router)
    app.include_router(auth.router)
    app.include_router(cards.router)
    app.include_router(comments.router)
    app.include_router(assignment.router)
    app.include_router(prds.router)
    app.include_router(chat.router)
    app.include_router(search.router)

    app.mount(
        "/console/assets",
        StaticFiles(directory=WEB_DIR),
        name="console-assets",
    )

    app.mount(
        "/chat/assets",
        StaticFiles(directory=WEB_DIR / "chat"),
        name="chat-assets",
    )

    app.mount(
        "/vendor",
        StaticFiles(directory=WEB_DIR / "vendor"),
        name="vendor-assets",
    )

    @app.get("/console", include_in_schema=False)
    async def console() -> FileResponse:
        """A small, build-free console so the API can be used by hand."""
        return FileResponse(WEB_DIR / "console.html")

    @app.get("/chat", include_in_schema=False)
    async def chat_page() -> FileResponse:
        """Gantry AI chat powered by the configured provider."""
        return FileResponse(WEB_DIR / "chat" / "index.html")

    @app.get("/", include_in_schema=False)
    async def root() -> JSONResponse:
        return JSONResponse(
            {
                "name": settings.app_name,
                "version": settings.api_version,
                "docs": "/docs",
                "console": "/console",
                "chat": "/chat",
                "health": "/api/v1/health",
            }
        )

    return app


app = create_app()
