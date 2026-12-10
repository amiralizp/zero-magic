# Model comparison — Offline Mock Baseline (CI Gate)

Generated 2026-12-10T09:28:57+00:00 by `scripts/compare_models.py`.
Mode: `mock`. Run date: 2026-12-10. Dataset version: 1. Cases: 4. Prompt: `v2`.

> This section is the deterministic offline mock baseline used as a CI gate. Mock latency/cost are not real-network numbers.

| Model | Prompt | Valid | Avg score | Testability | Coverage | Scope | P50 latency ms | P95 latency ms | Tokens | Est. cost USD | Errors |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| mock-strong | v2 | 100% | 100.0 | 100% | 100% | 100% | 0.66 | 0.92 | 6818 | $0.000000 | 0 |
| mock-fast | v2 | 100% | 92.5 | 100% | 100% | 25% | 0.43 | 0.78 | 6122 | $0.000000 | 0 |

## Run metadata

- Selected case IDs: prd-01, prd-13, prd-17, prd-18
- Total estimated cost (USD): $0.000000
- Budget stop: not triggered

## Notes

- Mock mode is deterministic and offline; it is a regression baseline, not vendor quality evidence.
- Live mode uses runtime Settings() / environment configuration; secrets are never printed.
- Per-case provider errors/timeouts/invalid JSON are recorded as `error_count` and scored as 0 for that case.
- Cost is estimated from token counts and local price table; verify vendor pricing before treating as invoice truth.

## Live Real-Model Comparison (pending)

No live 2-model run was executed in this environment (no secrets were read/printed; live run was not confirmed as configured/reachable). **No live scores were fabricated.**

Run this locally (after configuring OPENROUTER_API_KEY in your environment or local .env, which this repo loads at runtime) to populate real results:

``bash
python scripts/compare_models.py --live --models openai/gpt-4o-mini,google/gemini-2.0-flash-001 --prompt v2 --limit 25 --max-cost-usd 1.0 --json-out evals/results-live.json --out docs/model-comparison.md
``

This will write a clearly labeled **Live Real-Model Comparison** report to docs/model-comparison.md and JSON to evals/results-live.json (keeping evals/results.json mock baseline intact).
