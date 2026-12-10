"""Semantic search over cards and PRDs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..config import Settings
from ..schemas.actors import Actor
from ..schemas.common import ErrorEnvelope
from ..services.search import search_records
from ..repositories.factory import Repository
from .deps import get_settings, get_store, require_actor

router = APIRouter(prefix="/api/v1", tags=["search"])

_ERRORS = {
    401: {"model": ErrorEnvelope, "description": "Missing or unknown actor."},
    422: {"model": ErrorEnvelope, "description": "Invalid search parameters."},
    502: {"model": ErrorEnvelope, "description": "Embedding provider failed."},
}


@router.get("/search", responses=_ERRORS)
def search(
    _actor: Annotated[Actor, Depends(require_actor)],
    store: Annotated[Repository, Depends(get_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: Annotated[str, Query(..., min_length=1, max_length=500, description="Search query")],
    kind: Annotated[str, Query(description="cards, prds, or all")] = "all",
    limit: Annotated[int, Query(ge=1, le=50, description="Max results")] = 10,
) -> dict[str, object]:
    result = search_records(store, settings, q=q, kind=kind, limit=limit)
    return {
        "query": q.strip(),
        "kind": kind.strip().lower(),
        "items": [
            {
                "id": item.id,
                "kind": item.kind,
                "title": item.title,
                "snippet": item.snippet,
                "score": item.score,
            }
            for item in result.items
        ],
        "provider": result.provider,
        "model": result.model,
        "is_fallback": result.is_fallback,
    }
