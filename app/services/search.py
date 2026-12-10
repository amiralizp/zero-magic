"""Semantic/lexical search over cards and PRDs.

The service ranks in Python over repository records so it works with both the
in-memory store and PostgreSQL without pgvector. When a real embedding provider
is configured, vectors come from that provider; ``auto`` falls back to the local
lexical-hash embedder when the provider is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..ai.embeddings import (
    EmbeddingProviderError,
    EmbeddingResult,
    FallbackEmbeddingProvider,
    LocalHashEmbeddingProvider,
    build_embedding_provider,
    cosine,
)
from ..config import Settings
from ..domain_errors import AppError
from ..repositories.factory import Repository
from ..records import CardRecord, PRDRecord

_INVISIBLE_CHARS = frozenset("\u200b\u200c\u200d\u2060\ufeff\u3164\u115f\u1160\u180e\u2800")


@dataclass(frozen=True)
class SearchHit:
    id: str
    kind: str
    title: str
    snippet: str
    score: float


@dataclass(frozen=True)
class SearchResult:
    items: list[SearchHit]
    provider: str
    model: str
    is_fallback: bool


def _snippet(text: str, *, limit: int = 160) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _card_text(card: CardRecord) -> str:
    parts = [card.title or "", card.goal or "", *[item for item in (card.acceptance_criteria or []) if item]]
    return "\n".join(part for part in parts if part)


def _prd_text(prd: PRDRecord) -> str:
    return "\n".join(part for part in [prd.title or "", prd.body or ""] if part)


def _validate_query(query: str) -> str:
    raw = (query or "").strip()
    visible = "".join(ch for ch in raw if ch not in _INVISIBLE_CHARS).strip()
    if not visible:
        raise AppError(
            status_code=422,
            code="invalid_search_query",
            message="q is required.",
        )
    cleaned = " ".join(visible.split())
    if len(cleaned) > 500:
        raise AppError(
            status_code=422,
            code="invalid_search_query",
            message="q must be at most 500 characters.",
        )
    return cleaned


def _validate_kind(kind: str) -> str:
    value = (kind or "all").strip().lower()
    if value not in {"all", "cards", "prds"}:
        raise AppError(
            status_code=422,
            code="invalid_search_kind",
            message="kind must be one of: all, cards, prds.",
        )
    return value


def _validate_limit(limit: int) -> int:
    if not isinstance(limit, int) or limit < 1 or limit > 50:
        raise AppError(
            status_code=422,
            code="invalid_search_limit",
            message="limit must be between 1 and 50.",
        )
    return limit


def _score_documents(
    query: str,
    documents: list[tuple[str, str, str, str]],
    *,
    embedder,
) -> tuple[list[SearchHit], EmbeddingResult]:
    """Return ranked hits and the query embedding metadata.

    ``documents`` items are (kind, id, title, text).
    """
    query_result = embedder.embed_text(query)
    if query_result.is_fallback:
        # Keep metadata coherent: use local hash for the whole request.
        local = LocalHashEmbeddingProvider()
        query_result = local.embed_text(query)
        embedder = local

    scored: list[SearchHit] = []
    for kind, item_id, title, text in documents:
        doc_result = embedder.embed_text(text)
        if doc_result.is_fallback and not query_result.is_fallback:
            # Mixed provider outcome; restart fully with local hash for honesty.
            local = LocalHashEmbeddingProvider()
            query_result = local.embed_text(query)
            scored = []
            for kind2, item_id2, title2, text2 in documents:
                local_doc = local.embed_text(text2)
                scored.append(
                    SearchHit(
                        id=item_id2,
                        kind=kind2,
                        title=title2,
                        snippet=_snippet(text2),
                        score=round(cosine(query_result.vector, local_doc.vector), 6),
                    )
                )
            query_result = EmbeddingResult(
                vector=query_result.vector,
                provider=local.name,
                model=local.model,
                is_fallback=True,
                dimensions=query_result.dimensions,
            )
            break
        scored.append(
            SearchHit(
                id=item_id,
                kind=kind,
                title=title,
                snippet=_snippet(text),
                score=round(cosine(query_result.vector, doc_result.vector), 6),
            )
        )
    else:
        # no break
        pass

    scored.sort(key=lambda item: (-item.score, item.kind, item.id))
    return scored, query_result


def search_records(
    store: Repository,
    settings: Settings,
    *,
    q: str,
    kind: str = "all",
    limit: int = 10,
    provider=None,
) -> SearchResult:
    query = _validate_query(q)
    kind_value = _validate_kind(kind)
    limit_value = _validate_limit(limit)

    documents: list[tuple[str, str, str, str]] = []
    if kind_value in {"all", "cards"}:
        for card in store.list_cards():
            documents.append(("card", card.id, card.title, _card_text(card)))
    if kind_value in {"all", "prds"}:
        for prd in store.list_prds():
            documents.append(("prd", prd.id, prd.title, _prd_text(prd)))

    try:
        embedder = provider or build_embedding_provider(settings)
    except EmbeddingProviderError as exc:
        if settings.embedding_provider == "auto":
            embedder = LocalHashEmbeddingProvider()
        else:
            raise AppError(
                status_code=502,
                code="embedding_provider_failed",
                message=str(exc) or "Embedding provider is not configured.",
            ) from exc
    try:
        ranked, meta = _score_documents(query, documents, embedder=embedder)
    except EmbeddingProviderError as exc:
        # auto mode falls back cleanly; explicit provider errors are surfaced as
        # sanitized failures (no secrets).
        if isinstance(embedder, FallbackEmbeddingProvider) or settings.embedding_provider == "auto":
            local = LocalHashEmbeddingProvider()
            ranked, meta = _score_documents(query, documents, embedder=local)
            meta = EmbeddingResult(
                vector=meta.vector,
                provider=local.name,
                model=local.model,
                is_fallback=True,
                dimensions=meta.dimensions,
            )
        else:
            raise AppError(
                status_code=502,
                code="embedding_provider_failed",
                message=str(exc) or "Embedding provider request failed.",
            ) from exc

    return SearchResult(
        items=ranked[:limit_value],
        provider=meta.provider,
        model=meta.model,
        is_fallback=meta.is_fallback,
    )
