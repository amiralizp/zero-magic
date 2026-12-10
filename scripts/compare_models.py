"""Compare breakdown models on quality, latency, tokens and cost.

Default mode is deterministic/offline (mock providers, no network). Live mode uses
real OpenRouter-backed models via runtime Settings() and never prints secrets.

Examples:
    python scripts/compare_models.py --models mock-strong mock-fast
    python scripts/compare_models.py --live --models openai/gpt-4o-mini,google/gemini-2.0-flash-001 --prompt v2 --limit 25 --max-cost-usd 1.0
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ai.prompts import PROMPTS
from app.ai.providers.base import BreakdownProvider
from app.ai.providers.mock import MockProvider
from app.ai.providers.openrouter import OpenRouterProvider
from app.ai.tokens import PRICES, estimate_cost
from app.config import Settings
from app.services.breakdown import _validate_output
from evals.metrics import aggregate, evaluate, failed
from evals.run_evals import MAX_CARDS, load_dataset

DEFAULT_MODELS = ("mock-strong", "mock-fast")
DEFAULT_PRD_IDS = ("prd-01", "prd-13", "prd-17", "prd-18")
DEFAULT_OUT = Path(__file__).resolve().parent.parent / "docs" / "model-comparison.md"
DEFAULT_JSON_OUT = Path(__file__).resolve().parent.parent / "evals" / "results-live.json"
LIVE_NOTE = "Live Real-Model Comparison"
MOCK_NOTE = "Offline Mock Baseline (CI Gate)"


def _is_mock_model(name: str) -> bool:
    return name in {"mock-strong", "mock-fast"}


def redact_error(message: str, secrets: list[str] | None = None) -> str:
    """Redact secret values/tokens but preserve non-secret diagnostics."""
    import re

    text = " ".join(str(message).split())
    for secret in secrets or []:
        if secret:
            text = text.replace(secret, "[REDACTED]")

    # Scrub common token/header patterns (keep surrounding diagnostic text).
    patterns = [
        (r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]+", r"\1 [REDACTED]"),
        (r"\bsk-[A-Za-z0-9_\-]{8,}\b", "[REDACTED]"),
        (r"(?i)\b(api[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]+['\"]?", r"\1=[REDACTED]"),
    ]
    for pattern, repl in patterns:
        text = re.sub(pattern, repl, text)

    if len(text) > 240:
        text = text[:237] + "..."
    return text


def build_model(name: str, *, live: bool, settings: Settings | None = None) -> BreakdownProvider:
    if _is_mock_model(name):
        return MockProvider(name)
    if not live:
        raise ValueError(
            f"{name!r} is not a mock model. Pass --live to run real models."
        )
    cfg = settings or Settings.from_env()
    key = (cfg.openrouter_api_key or "").strip()
    if not key:
        raise ValueError(
            f"{name!r} needs OPENROUTER_API_KEY configured at runtime. "
            "Use mock models offline or set runtime env vars before --live."
        )
    return OpenRouterProvider(
        name=name,
        api_key=key,
        base_url=cfg.openrouter_base_url,
        timeout_seconds=max(1.0, float(cfg.breakdown_timeout_seconds)),
    )


async def run_one(
    provider: BreakdownProvider,
    prompt_key: str,
    case: dict[str, Any],
    *,
    secrets: list[str] | None = None,
) -> dict[str, Any]:
    prompt = PROMPTS[prompt_key]
    started = time.perf_counter()
    try:
        output = await provider.generate(
            title=case["title"],
            body=case["body"],
            system_prompt=prompt.system,
            prompt_version=prompt_key,
        )
        _validate_output(output.breakdown, MAX_CARDS)
    except Exception as exc:
        row = failed(redact_error(f"{type(exc).__name__}: {exc}", secrets))
        row.update(
            id=case["id"],
            title=case["title"],
            prompt=prompt_key,
            model=provider.name,
            latency_ms=round((time.perf_counter() - started) * 1000, 3),
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
        )
        return row

    metrics = evaluate(case, output.breakdown)
    metrics.update(
        id=case["id"],
        title=case["title"],
        prompt=prompt_key,
        model=provider.name,
        latency_ms=round((time.perf_counter() - started) * 1000, 3),
        input_tokens=output.input_tokens,
        output_tokens=output.output_tokens,
        cost_usd=estimate_cost(provider.name, output.input_tokens, output.output_tokens),
    )
    return metrics


def summarize_rows(rows: list[dict[str, Any]], *, model: str, prompt: str) -> dict[str, Any]:
    agg = aggregate(rows)
    return {
        "model": model,
        "prompt": prompt,
        "cases": int(agg["cases"]),
        "valid_rate": float(agg["valid_rate"]),
        "avg_score": float(agg["score"]),
        "score": float(agg["score"]),
        "testability": float(agg["testability"]),
        "coverage": float(agg["coverage"]),
        "scope_rate": float(agg["scope_rate"]),
        "avg_cards": float(agg["avg_cards"]),
        "avg_latency_ms": float(agg["avg_latency_ms"]),
        "p50_latency_ms": float(agg.get("p50_latency_ms", 0.0)),
        "p95_latency_ms": float(agg.get("p95_latency_ms", 0.0)),
        "total_tokens": int(agg["total_tokens"]),
        "estimated_cost_usd": float(agg["cost_usd"]),
        "cost_usd": float(agg["cost_usd"]),
        "error_count": int(agg.get("error_count", 0)),
    }


def _cases_for_run(data: dict[str, Any], *, prd_ids: list[str] | None, limit: int | None) -> list[dict[str, Any]]:
    cases = list(data.get("cases", []))
    if prd_ids:
        by_id = {case["id"]: case for case in cases}
        missing = [pid for pid in prd_ids if pid not in by_id]
        if missing:
            raise ValueError(f"Unknown PRD ids: {', '.join(missing)}")
        cases = [by_id[pid] for pid in prd_ids]
    if limit is not None:
        if limit < 1:
            raise ValueError("--limit must be >= 1")
        cases = cases[:limit]
    return cases


def run_comparison(
    *,
    models: list[str],
    prompt_key: str = "v2",
    prd_ids: list[str] | None = None,
    limit: int | None = None,
    live: bool = False,
    max_cost_usd: float | None = None,
    dataset: dict[str, Any] | None = None,
    settings: Settings | None = None,
    provider_factory: Any = None,
) -> dict[str, Any]:
    if prompt_key not in PROMPTS:
        raise ValueError(f"Unknown prompt: {prompt_key}")
    if max_cost_usd is not None and max_cost_usd < 0:
        raise ValueError("--max-cost-usd must be >= 0")
    data = dataset or load_dataset()
    cases = _cases_for_run(data, prd_ids=prd_ids, limit=limit)
    if not cases:
        raise ValueError("No cases selected")

    cfg = settings or (Settings.from_env() if live else None)
    secrets = [(cfg.openrouter_api_key or "")] if (cfg and cfg.openrouter_api_key) else []
    factory = provider_factory or (lambda name: build_model(name, live=live, settings=cfg))

    # Guardrail: in mock mode, refuse accidental live-model names.
    if not live:
        bad = [name for name in models if not _is_mock_model(name)]
        if bad:
            raise ValueError("Non-mock model ids require --live: " + ", ".join(bad))

    results: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    budget_exceeded = False
    budget_stop_message = None
    spent = 0.0

    for model_name in models:
        provider = factory(model_name)
        model_rows: list[dict[str, Any]] = []
        for case in cases:
            if max_cost_usd is not None and spent > max_cost_usd:
                budget_exceeded = True
                budget_stop_message = (
                    f"Budget cap exceeded before running remaining cases: "
                    f"spent={spent:.6f} usd > cap={max_cost_usd:.6f} usd"
                )
                break
            row = asyncio.run(run_one(provider, prompt_key, case, secrets=secrets))
            model_rows.append(row)
            rows.append(row)
            spent += float(row.get("cost_usd", 0.0) or 0.0)
            if max_cost_usd is not None and spent > max_cost_usd:
                budget_exceeded = True
                budget_stop_message = (
                    f"Budget cap exceeded after case {case['id']} for {model_name}: "
                    f"spent={spent:.6f} usd > cap={max_cost_usd:.6f} usd"
                )
                break
        if model_rows:
            results.append(summarize_rows(model_rows, model=model_name, prompt=prompt_key))
        if budget_exceeded:
            break

    mode = "live" if live else "mock"
    return {
        "mode": mode,
        "comparison_type": LIVE_NOTE if live else MOCK_NOTE,
        "run_date": datetime.now(timezone.utc).date().isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_version": data.get("version", 1),
        "case_count": len(cases),
        "selected_case_ids": [case["id"] for case in cases],
        "prompt_version": prompt_key,
        "prompts": [prompt_key],
        "models": [r["model"] for r in results],
        "max_cost_usd": max_cost_usd,
        "budget_exceeded": budget_exceeded,
        "budget_stop_message": budget_stop_message,
        "total_estimated_cost_usd": round(spent, 6),
        "results": results,
        "rows": rows,
    }


def render_markdown(report: dict[str, Any]) -> str:
    mode = report.get("mode", "mock")
    title = LIVE_NOTE if mode == "live" else MOCK_NOTE
    lines = [
        f"# Model comparison — {title}",
        "",
        f"Generated {report['generated_at']} by `scripts/compare_models.py`.",
        f"Mode: `{mode}`. Run date: {report['run_date']}. Dataset version: {report['dataset_version']}. Cases: {report['case_count']}. Prompt: `{report['prompt_version']}`.",
        "",
        "> " + (
            "This section is a real-model comparison. Numbers come from live provider runs and may vary by time/model availability."
            if mode == "live"
            else "This section is the deterministic offline mock baseline used as a CI gate. Mock latency/cost are not real-network numbers."
        ),
        "",
        "| Model | Prompt | Valid | Avg score | Testability | Coverage | Scope | P50 latency ms | P95 latency ms | Tokens | Est. cost USD | Errors |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in report["results"]:
        lines.append(
            f"| {result['model']} | {result['prompt']} | {result['valid_rate']:.0%} | "
            f"{result['avg_score']:.1f} | {result['testability']:.0%} | {result['coverage']:.0%} | "
            f"{result['scope_rate']:.0%} | {result['p50_latency_ms']:.2f} | {result['p95_latency_ms']:.2f} | "
            f"{result['total_tokens']} | ${result['estimated_cost_usd']:.6f} | {result['error_count']} |"
        )

    lines.extend(["", "## Run metadata", ""])
    lines.append(f"- Selected case IDs: {', '.join(report.get('selected_case_ids', []))}")
    lines.append(f"- Total estimated cost (USD): ${report.get('total_estimated_cost_usd', 0.0):.6f}")
    if report.get("max_cost_usd") is not None:
        lines.append(f"- Max cost cap (USD): ${report['max_cost_usd']:.6f}")
    if report.get("budget_exceeded"):
        lines.append(f"- Budget stop: {report.get('budget_stop_message')}")
    else:
        lines.append("- Budget stop: not triggered")

    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Mock mode is deterministic and offline; it is a regression baseline, not vendor quality evidence.",
            "- Live mode uses runtime Settings() / environment configuration; secrets are never printed.",
            "- Per-case provider errors/timeouts/invalid JSON are recorded as `error_count` and scored as 0 for that case.",
            "- Cost is estimated from token counts and local price table; verify vendor pricing before treating as invoice truth.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODELS), help="Model ids (comma-separated items also accepted)")
    parser.add_argument("--prompt", default="v2", help="Prompt version (default: v2)")
    parser.add_argument("--prompts", nargs="+", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--prds", nargs="+", default=None, help="PRD case ids to run (default: built-in small subset in mock mode, full dataset in --live when omitted)")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of selected cases")
    parser.add_argument("--live", action="store_true", help="Run real OpenRouter models using runtime Settings()")
    parser.add_argument("--max-cost-usd", type=float, default=None, help="Stop gracefully when estimated spend exceeds this cap")
    parser.add_argument("--json-out", type=Path, default=None, help="Write JSON report to this path")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Write Markdown report to this path")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    models: list[str] = []
    for item in args.models:
        models.extend([part.strip() for part in item.split(",") if part.strip()])
    if not models:
        raise SystemExit("No models provided")

    prompt_key = args.prompt
    if args.prompts:
        prompt_key = args.prompts[0]

    prd_ids = args.prds
    if prd_ids is None and not args.live:
        prd_ids = list(DEFAULT_PRD_IDS)

    json_out = args.json_out
    if json_out is None:
        json_out = DEFAULT_JSON_OUT if args.live else (Path(__file__).resolve().parent.parent / "evals" / "results-mock-compare.json")

    try:
        report = run_comparison(
            models=models,
            prompt_key=prompt_key,
            prd_ids=prd_ids,
            limit=args.limit,
            live=args.live,
            max_cost_usd=args.max_cost_usd,
        )
    except Exception as exc:
        msg = redact_error(str(exc), [])
        raise SystemExit(msg) from None

    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(report), encoding="utf-8")

    if not args.quiet:
        print(f"Mode: {report['mode']} ({report['comparison_type']})")
        print(f"Prompt: {report['prompt_version']}  Cases: {report['case_count']}  Dataset: v{report['dataset_version']}")
        for r in report["results"]:
            print(
                f"{r['model']:35} valid={r['valid_rate']:.0%} score={r['avg_score']:5.1f} "
                f"p50={r['p50_latency_ms']:.1f}ms p95={r['p95_latency_ms']:.1f}ms "
                f"tokens={r['total_tokens']} cost=${r['estimated_cost_usd']:.6f} errors={r['error_count']}"
            )
        if report.get("budget_exceeded"):
            print(f"BUDGET STOP: {report.get('budget_stop_message')}")
        print(f"JSON: {json_out}")
        print(f"Markdown: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
