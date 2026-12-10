"""Offline text embeddings and cosine ranking.

There is no embedding API in this project yet. This module implements a hashing
vectoriser: tokens are hashed into a fixed number of dimensions, signed, and
L2-normalised. It is deterministic, needs no model download, and behaves like a
lexical embedding, which is enough to demonstrate:

* how candidates are embedded once and stored;
* how a query embedding is compared with cosine similarity;
* why normalisation matters when texts differ in length.

The interface is what a real embedding provider would implement later. Swap
``embed`` for an API call and the ranking code does not change.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterable, Mapping

DIMENSIONS = 1024

_TOKEN = re.compile(r"[a-z0-9]+|[\u0600-\u06FF]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    return [match.group(0).casefold() for match in _TOKEN.finditer(text)]


def embed(text: str) -> tuple[float, ...]:
    vector = [0.0] * DIMENSIONS
    for token in tokenize(text):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % DIMENSIONS
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return tuple(vector)
    return tuple(value / norm for value in vector)


def cosine(a: Iterable[float], b: Iterable[float]) -> float:
    left = tuple(a)
    right = tuple(b)
    if len(left) != len(right):
        raise ValueError("vectors must have the same dimensions")
    dot = sum(x * y for x, y in zip(left, right))
    # Inputs from ``embed`` are normalised; clamping hides float noise.
    return max(-1.0, min(1.0, dot))


def rank(
    query: str,
    candidates: Mapping[str, str] | Iterable[tuple[str, str]],
    *,
    limit: int = 3,
) -> list[tuple[str, float]]:
    """Return ``(key, score)`` pairs, best first, ties broken by key."""

    items = candidates.items() if isinstance(candidates, Mapping) else candidates
    query_vector = embed(query)
    scored = [
        (key, cosine(query_vector, embed(text)))
        for key, text in items
    ]
    scored.sort(key=lambda pair: (-pair[1], pair[0]))
    return scored[:limit]


def search(
    query: str,
    documents: Mapping[str, str],
    *,
    minimum: float = 0.0,
    limit: int = 5,
) -> list[tuple[str, float]]:
    return [
        (key, score)
        for key, score in rank(query, documents, limit=len(documents))
        if score > minimum
    ][:limit]


# --- real-provider extension (Phase 3A) ---

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from ..config import Settings


@dataclass(frozen=True)
class EmbeddingResult:
    vector: tuple[float, ...]
    provider: str
    model: str
    is_fallback: bool = False
    dimensions: int = 0

    def __post_init__(self) -> None:
        if not self.dimensions:
            object.__setattr__(self, "dimensions", len(self.vector))


class EmbeddingProvider(Protocol):
    name: str
    model: str

    def embed_text(self, text: str) -> EmbeddingResult:
        ...


class LocalHashEmbeddingProvider:
    name = "local_hash"

    def __init__(self, model: str = "local-hash-v1") -> None:
        self.model = model

    def embed_text(self, text: str) -> EmbeddingResult:
        vector = embed(text)
        return EmbeddingResult(
            vector=vector,
            provider=self.name,
            model=self.model,
            is_fallback=False,
            dimensions=len(vector),
        )


class EmbeddingProviderError(RuntimeError):
    """Sanitized embedding provider failure (never includes secrets)."""


def _normalize_vector(values: list[Any]) -> tuple[float, ...]:
    if not isinstance(values, list) or not values:
        raise EmbeddingProviderError("embedding provider returned an invalid vector")
    try:
        vector = tuple(float(value) for value in values)
    except (TypeError, ValueError) as exc:
        raise EmbeddingProviderError("embedding provider returned a non-numeric vector") from exc
    if any(not math.isfinite(value) for value in vector):
        raise EmbeddingProviderError("embedding provider returned a non-finite vector")
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return vector
    return tuple(value / norm for value in vector)


class OpenAICompatibleEmbeddingProvider:
    name = "openai_compatible"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 15.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def embed_text(self, text: str) -> EmbeddingResult:
        if not self.api_key:
            raise EmbeddingProviderError("embedding provider key is not configured")
        url = self.base_url + "/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": self.model, "input": text}
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
                response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise EmbeddingProviderError(
                f"embedding provider request failed with status {status}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise EmbeddingProviderError("embedding provider request timed out") from exc
        except httpx.HTTPError as exc:
            raise EmbeddingProviderError("embedding provider request failed") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise EmbeddingProviderError("embedding provider returned invalid JSON") from exc

        try:
            item = data["data"][0]
            vector = _normalize_vector(item["embedding"])
        except Exception as exc:
            raise EmbeddingProviderError(
                "embedding provider returned an invalid embedding payload"
            ) from exc

        model = str(data.get("model") or self.model)
        return EmbeddingResult(
            vector=vector,
            provider=self.name,
            model=model,
            is_fallback=False,
            dimensions=len(vector),
        )


class FallbackEmbeddingProvider:
    """Use a real embedding provider when configured, else local hash.

    In `auto` mode, configuration/upstream failures fall back to the local
    lexical-hash embedder so search remains available without secrets.
    """

    name = "auto"

    def __init__(self, *, primary: EmbeddingProvider | None, fallback: LocalHashEmbeddingProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.model = primary.model if primary is not None else fallback.model

    def embed_text(self, text: str) -> EmbeddingResult:
        if self.primary is None:
            result = self.fallback.embed_text(text)
            return EmbeddingResult(
                vector=result.vector,
                provider=result.provider,
                model=result.model,
                is_fallback=True,
                dimensions=result.dimensions,
            )
        try:
            return self.primary.embed_text(text)
        except EmbeddingProviderError:
            result = self.fallback.embed_text(text)
            return EmbeddingResult(
                vector=result.vector,
                provider=result.provider,
                model=result.model,
                is_fallback=True,
                dimensions=result.dimensions,
            )


def build_embedding_provider(
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
) -> EmbeddingProvider:
    provider = (settings.embedding_provider or "auto").strip().lower()
    local = LocalHashEmbeddingProvider()

    if provider == "local_hash":
        return local

    key = (settings.embedding_api_key or "").strip()
    if not key:
        # Fallback to OpenRouter key only when appropriate for OpenAI-compatible endpoints.
        key = (settings.openrouter_api_key or "").strip()
    base = (settings.embedding_api_base or "").strip().rstrip("/")
    if not base:
        base = (settings.openrouter_base_url or "").strip().rstrip("/")

    remote: OpenAICompatibleEmbeddingProvider | None = None
    if key and base:
        remote = OpenAICompatibleEmbeddingProvider(
            api_key=key,
            base_url=base,
            model=settings.embedding_model,
            timeout_seconds=settings.embedding_timeout_seconds,
            transport=transport,
        )

    if provider == "openai_compatible":
        if remote is None:
            raise EmbeddingProviderError("embedding provider is not configured")
        return remote

    # auto
    return FallbackEmbeddingProvider(primary=remote, fallback=local)
