# Embedding-based search

Gantry supports semantic-style ranking for PRDs/cards with an honest provider chain.

## Provider modes (`app/config.py` / env)

- `EMBEDDING_PROVIDER=auto` (default): use a real OpenAI-compatible embedding provider when configured; fall back to the local lexical-hash embedder when not configured or when the remote provider fails.
- `EMBEDDING_PROVIDER=openai_compatible`: require a configured remote embedding endpoint.
- `EMBEDDING_PROVIDER=local_hash`: force the offline lexical-hash embedder (deterministic, no network).

Related settings:

- `EMBEDDING_MODEL` (default `openai/text-embedding-3-small`)
- `EMBEDDING_API_BASE` (optional; defaults to `OPENROUTER_BASE_URL` when using OpenRouter-compatible config)
- `EMBEDDING_API_KEY` (optional; falls back to `OPENROUTER_API_KEY` only when appropriate)
- `EMBEDDING_TIMEOUT_SECONDS` (bounded positive timeout)

Secrets are never logged, never returned by the API, and never passed to runner subprocesses.

## Local lexical-hash fallback

The local embedder (`app/ai/embeddings.py`) is a deterministic hashing vectorizer (1024 dims, L2-normalized, cosine similarity). It is lexical: it matches shared vocabulary/tokens, not true semantic paraphrases. It exists so search works without external secrets and remains portable.

## Real provider path

`OpenAICompatibleEmbeddingProvider` calls `POST <base>/embeddings` with `model` + `input`, validates the returned vector, and raises sanitized errors (no key leakage). In `auto` mode, failures fall back to `local_hash` and the API response marks `is_fallback=true`.

## API

`GET /api/v1/search` (authenticated)

Query params:

- `q` (required, non-empty visible text, max 500 chars)
- `kind` = `all` | `cards` | `prds` (default `all`)
- `limit` = 1..50 (default `10`)

Response includes ranked `items` (`id`, `kind`, `title`, `snippet`, `score`) and embedding metadata (`provider`, `model`, `is_fallback`).

## Portability / storage

Search ranking is computed in Python over repository records (`app/services/search.py`). No pgvector extension, no vector column, and no DB-specific vector operator is required; the same path works with the in-memory store and PostgreSQL.

## Local demo script

`scripts/embedding_ranking.py` still generates the lexical demo report using the local hash embedder.
