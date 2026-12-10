from __future__ import annotations

import httpx

from app.ai.embeddings import (
    EmbeddingProviderError,
    FallbackEmbeddingProvider,
    LocalHashEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
    build_embedding_provider,
)
from app.config import Settings
from tests.helpers import create_card, create_prd, headers, make_client


def _embedding_response(vector: list[float], model: str = "text-embedding-test") -> httpx.Response:
    return httpx.Response(200, json={"data": [{"embedding": vector, "index": 0}], "model": model})


def test_openai_compatible_embedding_provider_happy_path_and_no_key_leak():
    secret = "sk-test-SECRET-123"
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = request.content.decode("utf-8")
        return _embedding_response([3.0, 4.0], model="remote-embed-v1")

    provider = OpenAICompatibleEmbeddingProvider(
        api_key=secret,
        base_url="https://example.test/v1",
        model="openai/text-embedding-3-small",
        timeout_seconds=5.0,
        transport=httpx.MockTransport(handler),
    )

    result = provider.embed_text("hello world")

    assert seen["url"] == "https://example.test/v1/embeddings"
    assert seen["auth"] == f"Bearer {secret}"
    assert result.provider == "openai_compatible"
    assert result.model == "remote-embed-v1"
    assert result.is_fallback is False
    # normalized [3,4] => [0.6,0.8]
    assert abs(result.vector[0] - 0.6) < 1e-9
    assert abs(result.vector[1] - 0.8) < 1e-9

    # error path: sanitized, no key leak
    def failing(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": f"bad key {secret}"}})

    bad = OpenAICompatibleEmbeddingProvider(
        api_key=secret,
        base_url="https://example.test/v1",
        model="m",
        transport=httpx.MockTransport(failing),
    )
    try:
        bad.embed_text("hello")
        raise AssertionError("expected EmbeddingProviderError")
    except EmbeddingProviderError as exc:
        message = str(exc)
        assert "401" in message
        assert secret not in message
        assert "bad key" not in message


def test_fallback_provider_uses_remote_when_configured_and_falls_back_on_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return _embedding_response([1.0, 0.0], model="remote-ok")

    remote = OpenAICompatibleEmbeddingProvider(
        api_key="k",
        base_url="https://example.test/v1",
        model="remote-ok",
        transport=httpx.MockTransport(handler),
    )
    local = LocalHashEmbeddingProvider()
    provider = FallbackEmbeddingProvider(primary=remote, fallback=local)
    ok = provider.embed_text("same text")
    assert ok.provider == "openai_compatible"
    assert ok.is_fallback is False
    assert ok.model == "remote-ok"

    # missing key / unconfigured auto => local fallback
    auto = build_embedding_provider(Settings(embedding_provider="auto", embedding_api_key="", openrouter_api_key=None))
    missing = auto.embed_text("same text")
    assert missing.provider == "local_hash"
    assert missing.is_fallback is True

    # upstream timeout/failure => local fallback
    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=_)

    failing_remote = OpenAICompatibleEmbeddingProvider(
        api_key="k",
        base_url="https://example.test/v1",
        model="remote-timeout",
        transport=httpx.MockTransport(timeout),
    )
    fallback = FallbackEmbeddingProvider(primary=failing_remote, fallback=LocalHashEmbeddingProvider())
    result = fallback.embed_text("same text")
    assert result.provider == "local_hash"
    assert result.is_fallback is True
    assert len(result.vector) == 1024


def test_search_endpoint_auth_validation_filters_and_metadata():
    client = make_client(embedding_provider="local_hash")

    # unauthenticated
    unauth = make_client(auth=False, embedding_provider="local_hash")
    res = unauth.get("/api/v1/search", params={"q": "comments"})
    assert res.status_code == 401

    # invalid params
    assert client.get("/api/v1/search", params={"q": "   "}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "\u200b"}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "ok", "kind": "nope"}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "ok", "limit": 0}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "ok", "limit": 51}).status_code == 422

    # seed data
    card = create_card(client, title="Add comments to cards", goal="Let people discuss a card where the work happens.")
    prd = create_prd(client, title="Card comments PRD", body="Users need comments on cards with author and body.")

    # ranks / returns metadata
    res = client.get("/api/v1/search", params={"q": "comments on cards", "kind": "all", "limit": 10})
    assert res.status_code == 200
    body = res.json()
    assert body["provider"] == "local_hash"
    assert body["is_fallback"] is False
    assert body["model"]
    ids = [(item["kind"], item["id"]) for item in body["items"]]
    assert ("card", card["id"]) in ids
    assert ("prd", prd["id"]) in ids
    assert all("score" in item and "snippet" in item and "title" in item for item in body["items"])

    # kind filters
    cards_only = client.get("/api/v1/search", params={"q": "comments", "kind": "cards"})
    assert cards_only.status_code == 200
    assert cards_only.json()["items"]
    assert all(item["kind"] == "card" for item in cards_only.json()["items"])

    prds_only = client.get("/api/v1/search", params={"q": "comments", "kind": "prds"})
    assert prds_only.status_code == 200
    assert prds_only.json()["items"]
    assert all(item["kind"] == "prd" for item in prds_only.json()["items"])
