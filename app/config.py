"""Application settings.

Everything is read once, from environment variables, when the app is created.
Tests build their own Settings so limits can be tightened without patching
module globals.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_FRONTEND_ORIGIN = "http://localhost:5173"
DEFAULT_TIMEOUT = 15.0
DEFAULT_RATE_LIMIT = 5
DEFAULT_RATE_WINDOW = 60.0
DEFAULT_LOGIN_RATE_LIMIT = 5
DEFAULT_LOGIN_RATE_WINDOW = 60.0
DEFAULT_LOGIN_IP_RATE_LIMIT = 30
DEFAULT_LOGIN_IP_RATE_WINDOW = 60.0
DEFAULT_MAX_PRD_CHARS = 20_000
DEFAULT_MAX_CARDS = 10
DEFAULT_RETRIES = 2
DEFAULT_PROMPT = "v2"
DEFAULT_PRIMARY_MODEL = "mock-strong"
DEFAULT_FALLBACK_MODEL = "mock-fast"
DEFAULT_OPENROUTER_BASE = "https://openrouter.ai/api/v1"
DEFAULT_CHAT_BASE = "https://api.deepseek.com"
DEFAULT_CHAT_MODEL = "deepseek-flash"
DEFAULT_CHAT_PROVIDER = "DeepSeek"
DEFAULT_CHAT_MAX_TOKENS_CAP = 2048
DEFAULT_CHAT_RATE_LIMIT = 20
DEFAULT_CHAT_RATE_WINDOW_SECONDS = 60.0
DEFAULT_TOKEN_TTL_SECONDS = 3600
DEFAULT_RUNNER_TIMEOUT_SECONDS = 300
DEFAULT_RUNNER_MAX_TURNS = 20
DEFAULT_RUNNER_MAX_COST_USD = 1.0
DEFAULT_RUNNER_POLL_INTERVAL_SECONDS = 10.0
DEFAULT_RUNNER_GITHUB_API_BASE = "https://api.github.com"
DEFAULT_RUNNER_GITHUB_BASE_BRANCH = "main"
DEFAULT_EMBEDDING_PROVIDER = "auto"
DEFAULT_EMBEDDING_MODEL = "openai/text-embedding-3-small"
DEFAULT_EMBEDDING_TIMEOUT_SECONDS = 15.0


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


def load_dotenv(path: str | os.PathLike[str] = ".env") -> None:
    """Load a local ``.env`` file into ``os.environ`` without overriding it.

    The project keeps secrets out of code and out of the repository, and a
    developer should not have to export every variable before ``uvicorn``. Real
    environment variables always win, so deployments and tests are unaffected.
    """
    candidates = [path]
    repo_env = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if os.path.abspath(str(path)) != os.path.abspath(repo_env):
        candidates.append(repo_env)
    lines = None
    for candidate in candidates:
        try:
            with open(candidate, encoding="utf-8") as handle:
                lines = handle.readlines()
            break
        except OSError:
            continue
    if lines is None:
        return

    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        name, _, value = entry.partition("=")
        name = name.strip()
        if name.startswith("export "):
            name = name[len("export ") :].strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    app_name: str = "Gantry API"
    api_version: str = "0.3.0"
    environment: str = "development"

    frontend_origin: str = DEFAULT_FRONTEND_ORIGIN

    breakdown_timeout_seconds: float = DEFAULT_TIMEOUT
    breakdown_rate_limit: int = DEFAULT_RATE_LIMIT
    breakdown_rate_window_seconds: float = DEFAULT_RATE_WINDOW
    max_prd_chars: int = DEFAULT_MAX_PRD_CHARS
    max_cards_per_breakdown: int = DEFAULT_MAX_CARDS
    model_retries: int = DEFAULT_RETRIES
    default_prompt_version: str = DEFAULT_PROMPT
    chat_api_key: str = field(default="", repr=False)
    chat_base_url: str = DEFAULT_CHAT_BASE
    chat_models_url: str = ""
    chat_model: str = DEFAULT_CHAT_MODEL
    chat_provider: str = DEFAULT_CHAT_PROVIDER
    chat_session: str = ""
    chat_max_tokens_cap: int = DEFAULT_CHAT_MAX_TOKENS_CAP
    chat_allowed_models: tuple[str, ...] = ()
    chat_rate_limit: int = DEFAULT_CHAT_RATE_LIMIT
    chat_rate_window_seconds: float = DEFAULT_CHAT_RATE_WINDOW_SECONDS

    # PostgreSQL is the durable store. Empty means the in-memory repository.
    database_url: str = field(default="", repr=False)

    # Signed-token identity. The secret is never printed or returned.
    jwt_secret: str = field(default="", repr=False)
    token_ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS
    login_rate_limit: int = DEFAULT_LOGIN_RATE_LIMIT
    login_rate_window_seconds: float = DEFAULT_LOGIN_RATE_WINDOW
    login_ip_rate_limit: int = DEFAULT_LOGIN_IP_RATE_LIMIT
    login_ip_rate_window_seconds: float = DEFAULT_LOGIN_IP_RATE_WINDOW

    primary_model: str = DEFAULT_PRIMARY_MODEL
    fallback_model: str = DEFAULT_FALLBACK_MODEL

    openrouter_api_key: str | None = field(default=None, repr=False)
    openrouter_base_url: str = DEFAULT_OPENROUTER_BASE

    # Embeddings for semantic search. auto uses a real provider when configured,
    # otherwise falls back to the local lexical-hash embedder. Secrets are never
    # logged, returned to clients, or passed to runner subprocesses.
    embedding_provider: str = DEFAULT_EMBEDDING_PROVIDER
    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    embedding_api_base: str = ""
    embedding_api_key: str = field(default="", repr=False)
    embedding_timeout_seconds: float = DEFAULT_EMBEDDING_TIMEOUT_SECONDS

    # Runner guardrails (agent execution). Secrets are never passed through.
    runner_timeout_seconds: int = DEFAULT_RUNNER_TIMEOUT_SECONDS
    runner_max_turns: int = DEFAULT_RUNNER_MAX_TURNS
    runner_max_cost_usd: float = DEFAULT_RUNNER_MAX_COST_USD
    runner_agent_api_key: str = field(default="", repr=False)
    runner_poll_interval_seconds: float = DEFAULT_RUNNER_POLL_INTERVAL_SECONDS

    # Trusted post-test publisher only (NEVER passed to agent/test subprocess env).
    runner_github_token: str = field(default="", repr=False)
    runner_github_repo: str = ""
    runner_github_base_branch: str = DEFAULT_RUNNER_GITHUB_BASE_BRANCH
    runner_github_api_base: str = DEFAULT_RUNNER_GITHUB_API_BASE

    def __post_init__(self) -> None:
        if not self.chat_allowed_models:
            object.__setattr__(self, "chat_allowed_models", (self.chat_model,))
        provider = (self.embedding_provider or DEFAULT_EMBEDDING_PROVIDER).strip().lower()
        if provider not in {"auto", "openai_compatible", "local_hash"}:
            provider = DEFAULT_EMBEDDING_PROVIDER
        if provider != self.embedding_provider:
            object.__setattr__(self, "embedding_provider", provider)
        model = (self.embedding_model or DEFAULT_EMBEDDING_MODEL).strip() or DEFAULT_EMBEDDING_MODEL
        if model != self.embedding_model:
            object.__setattr__(self, "embedding_model", model)
        embedding_base = (self.embedding_api_base or "").strip().rstrip("/")
        if embedding_base != self.embedding_api_base:
            object.__setattr__(self, "embedding_api_base", embedding_base)
        embedding_key = (self.embedding_api_key or "").strip()
        if embedding_key != self.embedding_api_key:
            object.__setattr__(self, "embedding_api_key", embedding_key)
        timeout = self.embedding_timeout_seconds
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            timeout = DEFAULT_EMBEDDING_TIMEOUT_SECONDS
        timeout = min(float(timeout), 120.0)
        if timeout != self.embedding_timeout_seconds:
            object.__setattr__(self, "embedding_timeout_seconds", timeout)
        if self.runner_timeout_seconds < 1:
            object.__setattr__(self, "runner_timeout_seconds", DEFAULT_RUNNER_TIMEOUT_SECONDS)
        if self.runner_max_turns < 1:
            object.__setattr__(self, "runner_max_turns", DEFAULT_RUNNER_MAX_TURNS)
        if self.runner_max_cost_usd <= 0:
            object.__setattr__(self, "runner_max_cost_usd", DEFAULT_RUNNER_MAX_COST_USD)
        if self.runner_poll_interval_seconds <= 0:
            object.__setattr__(self, "runner_poll_interval_seconds", DEFAULT_RUNNER_POLL_INTERVAL_SECONDS)
        repo = (self.runner_github_repo or "").strip()
        if repo != self.runner_github_repo:
            object.__setattr__(self, "runner_github_repo", repo)
        base = (self.runner_github_base_branch or "").strip() or DEFAULT_RUNNER_GITHUB_BASE_BRANCH
        if base != self.runner_github_base_branch:
            object.__setattr__(self, "runner_github_base_branch", base)
        api_base = (self.runner_github_api_base or "").strip() or DEFAULT_RUNNER_GITHUB_API_BASE
        if api_base != self.runner_github_api_base:
            object.__setattr__(self, "runner_github_api_base", api_base.rstrip("/"))

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        key = os.getenv("OPENROUTER_API_KEY") or None
        return cls(
            environment=os.getenv("APP_ENV", "production"),
            frontend_origin=os.getenv("FRONTEND_ORIGIN", DEFAULT_FRONTEND_ORIGIN),
            breakdown_timeout_seconds=_float("BREAKDOWN_TIMEOUT_SECONDS", DEFAULT_TIMEOUT),
            breakdown_rate_limit=_int("BREAKDOWN_RATE_LIMIT", DEFAULT_RATE_LIMIT),
            breakdown_rate_window_seconds=_float(
                "BREAKDOWN_RATE_WINDOW_SECONDS", DEFAULT_RATE_WINDOW
            ),
            max_prd_chars=_int("MAX_PRD_CHARS", DEFAULT_MAX_PRD_CHARS),
            max_cards_per_breakdown=_int("MAX_CARDS_PER_BREAKDOWN", DEFAULT_MAX_CARDS),
            model_retries=_int("MODEL_RETRIES", DEFAULT_RETRIES),
            default_prompt_version=os.getenv("DEFAULT_PROMPT_VERSION", DEFAULT_PROMPT),
            chat_api_key=os.getenv("CHAT_API_KEY", ""),
            chat_base_url=os.getenv("CHAT_BASE_URL", DEFAULT_CHAT_BASE),
            chat_models_url=os.getenv("CHAT_MODELS_URL", ""),
            chat_model=(chat_model := os.getenv("CHAT_MODEL", DEFAULT_CHAT_MODEL)),
            chat_provider=os.getenv("CHAT_PROVIDER", DEFAULT_CHAT_PROVIDER),
            chat_session=os.getenv("CHAT_SESSION", ""),
            chat_max_tokens_cap=_int("CHAT_MAX_TOKENS_CAP", DEFAULT_CHAT_MAX_TOKENS_CAP),
            chat_allowed_models=tuple(
                item.strip()
                for item in os.getenv("CHAT_ALLOWED_MODELS", chat_model).split(",")
                if item.strip()
            ),
            chat_rate_limit=_int("CHAT_RATE_LIMIT", DEFAULT_CHAT_RATE_LIMIT),
            chat_rate_window_seconds=_float(
                "CHAT_RATE_WINDOW_SECONDS", DEFAULT_CHAT_RATE_WINDOW_SECONDS
            ),
            database_url=os.getenv("DATABASE_URL", ""),
            jwt_secret=os.getenv("JWT_SECRET", ""),
            token_ttl_seconds=_int("TOKEN_TTL_SECONDS", DEFAULT_TOKEN_TTL_SECONDS),
            login_rate_limit=_int("LOGIN_RATE_LIMIT", DEFAULT_LOGIN_RATE_LIMIT),
            login_rate_window_seconds=_float(
                "LOGIN_RATE_WINDOW_SECONDS", DEFAULT_LOGIN_RATE_WINDOW
            ),
            login_ip_rate_limit=_int("LOGIN_IP_RATE_LIMIT", DEFAULT_LOGIN_IP_RATE_LIMIT),
            login_ip_rate_window_seconds=_float(
                "LOGIN_IP_RATE_WINDOW_SECONDS", DEFAULT_LOGIN_IP_RATE_WINDOW
            ),
            primary_model=os.getenv("MODEL_PRIMARY", DEFAULT_PRIMARY_MODEL),
            fallback_model=os.getenv("MODEL_FALLBACK", DEFAULT_FALLBACK_MODEL),
            openrouter_api_key=key,
            openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", DEFAULT_EMBEDDING_PROVIDER),
            embedding_model=os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
            embedding_api_base=os.getenv("EMBEDDING_API_BASE", ""),
            embedding_api_key=os.getenv("EMBEDDING_API_KEY", ""),
            embedding_timeout_seconds=_float(
                "EMBEDDING_TIMEOUT_SECONDS", DEFAULT_EMBEDDING_TIMEOUT_SECONDS
            ),
            runner_timeout_seconds=_int("RUNNER_TIMEOUT_SECONDS", DEFAULT_RUNNER_TIMEOUT_SECONDS),
            runner_max_turns=_int("RUNNER_MAX_TURNS", DEFAULT_RUNNER_MAX_TURNS),
            runner_max_cost_usd=_float("RUNNER_MAX_COST_USD", DEFAULT_RUNNER_MAX_COST_USD),
            runner_agent_api_key=os.getenv("RUNNER_AGENT_API_KEY", ""),
            runner_poll_interval_seconds=_float(
                "RUNNER_POLL_INTERVAL_SECONDS", DEFAULT_RUNNER_POLL_INTERVAL_SECONDS
            ),
            runner_github_token=os.getenv("RUNNER_GITHUB_TOKEN", ""),
            runner_github_repo=os.getenv("RUNNER_GITHUB_REPO", ""),
            runner_github_base_branch=os.getenv(
                "RUNNER_GITHUB_BASE_BRANCH", DEFAULT_RUNNER_GITHUB_BASE_BRANCH
            ),
            runner_github_api_base=os.getenv(
                "RUNNER_GITHUB_API_BASE", DEFAULT_RUNNER_GITHUB_API_BASE
            ),
        )
