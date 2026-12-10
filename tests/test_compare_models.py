from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.providers.base import ProviderOutput
from app.schemas.prds import Breakdown, CardDraft
from evals.run_evals import load_dataset

_SPEC = importlib.util.spec_from_file_location(
    "compare_models_script", ROOT / "scripts" / "compare_models.py"
)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

redact_error = _MOD.redact_error
render_markdown = _MOD.render_markdown
run_comparison = _MOD.run_comparison


class FakeProvider:
    def __init__(self, name: str, *, latency_ms: float = 10.0, fail_on: set[str] | None = None, error: str = "boom"):
        self.name = name
        self.latency_ms = latency_ms
        self.fail_on = fail_on or set()
        self.error = error
        self.calls: list[str] = []

    async def generate(self, *, title: str, body: str, system_prompt: str, prompt_version: str, temperature: float = 0.0):
        self.calls.append(title)
        if title in self.fail_on:
            raise RuntimeError(self.error)
        breakdown = Breakdown(
            cards=[
                CardDraft(
                    title=f"{title[:20]} plan",
                    goal="Deliver the requested change with observable behavior.",
                    acceptance_criteria=[
                        "GET /api/v1/example returns 200 with a JSON body.",
                        "Invalid input returns 422 with a structured error.",
                    ],
                    depends_on=[],
                )
            ]
        )
        return ProviderOutput(breakdown=breakdown, input_tokens=100, output_tokens=50, latency_ms=self.latency_ms)


def _small_dataset() -> dict:
    data = load_dataset()
    # pick 3 cases for speed/determinism
    wanted = {"prd-01", "prd-13", "prd-17"}
    cases = [c for c in data["cases"] if c["id"] in wanted]
    return {"version": data["version"], "cases": cases}


def test_comparison_report_includes_mode_latency_percentiles_and_totals():
    ds = _small_dataset()
    report = run_comparison(
        models=["mock-strong", "mock-fast"],
        prompt_key="v2",
        limit=3,
        live=False,
        dataset=ds,
        provider_factory=lambda name: FakeProvider(name, latency_ms=12.0 if name == "mock-strong" else 30.0),
    )

    assert report["mode"] == "mock"
    assert report["comparison_type"] == "Offline Mock Baseline (CI Gate)"
    assert report["run_date"]
    assert report["dataset_version"] == ds["version"]
    assert report["case_count"] == 3
    assert report["prompt_version"] == "v2"
    assert len(report["results"]) == 2

    for row in report["results"]:
        assert row["model"] in {"mock-strong", "mock-fast"}
        assert 0.0 <= row["valid_rate"] <= 1.0
        assert "avg_score" in row
        assert "testability" in row
        assert "coverage" in row
        assert "scope_rate" in row
        assert "p50_latency_ms" in row
        assert "p95_latency_ms" in row
        assert row["p95_latency_ms"] >= row["p50_latency_ms"] >= 0
        assert row["total_tokens"] > 0
        assert row["estimated_cost_usd"] >= 0.0
        assert row["error_count"] == 0

    md = render_markdown(report)
    assert "Offline Mock Baseline (CI Gate)" in md
    assert "P50 latency ms" in md
    assert "P95 latency ms" in md


def test_budget_cap_stops_cleanly_without_crashing():
    ds = _small_dataset()
    calls = {"count": 0}

    def factory(name: str):
        # each case returns cost-producing output; use a real-ish priced model name via estimate_cost by patching?
        # easier: use a provider and then rely on max_cost_usd=0.0 to stop after first case.
        return FakeProvider(name, latency_ms=5.0)

    # max_cost_usd=0.0 means after first case (cost 0 for unknown model) it will exceed? cost is 0.0, so not exceeded.
    # Use a model name with known price and enough tokens to create cost.
    report = run_comparison(
        models=["openai/gpt-4o-mini", "google/gemini-2.0-flash-001"],
        prompt_key="v2",
        limit=3,
        live=True,
        max_cost_usd=0.0,
        dataset=ds,
        settings=type("S", (), {"openrouter_api_key": "", "openrouter_base_url": "https://example.invalid", "breakdown_timeout_seconds": 1.0})(),
        provider_factory=factory,
    )

    # first case runs (spent becomes >0), then budget triggers before next case
    assert report["budget_exceeded"] is True
    assert report["budget_stop_message"]
    assert len(report["rows"]) == 1
    assert report["results"][0]["cases"] == 1
    assert len(report["models"]) == 1  # stopped before second model


def test_provider_failure_records_error_and_redacts_secret_without_aborting():
    ds = _small_dataset()
    secret = "sk-test-SECRET-123"
    failing_title = ds["cases"][1]["title"]
    provider = FakeProvider(
        "mock-strong",
        fail_on={failing_title},
        error=f"timeout Authorization: Bearer {secret} HTTP 401",
    )

    report = run_comparison(
        models=["mock-strong"],
        prompt_key="v2",
        limit=3,
        live=False,
        dataset=ds,
        provider_factory=lambda name: provider,
    )

    assert report["case_count"] == 3
    assert len(report["rows"]) == 3
    row = report["results"][0]
    assert row["error_count"] == 1
    assert row["cases"] == 3
    assert row["valid_rate"] < 1.0
    # no secret leaked, but safe diagnostics remain readable
    serialized = str(report)
    assert secret not in serialized
    assert "sk-test-SECRET-123" not in serialized
    failed_rows = [r for r in report["rows"] if r.get("error")]
    ok_rows = [r for r in report["rows"] if not r.get("error")]
    assert len(failed_rows) == 1
    assert failed_rows[0]["score"] == 0.0
    assert len(ok_rows) == 2
    err = failed_rows[0]["error"]
    assert "timeout" in err.lower()
    assert "401" in err
    assert "Bearer [REDACTED]" in err
    assert secret not in err


def test_redact_error_removes_secret_and_truncates():
    secret = "sk-abc123SECRET999"
    msg = redact_error(f"RuntimeError: bad key {secret}", secrets=[secret])
    assert secret not in msg
    assert "[REDACTED]" in msg

    long = redact_error("X" * 500)
    assert len(long) <= 240


def test_redact_error_preserves_safe_diagnostics():
    missing = redact_error(
        "ValueError: 'openai/gpt-4o-mini' needs OPENROUTER_API_KEY configured at runtime. Use mock models offline."
    )
    assert "OPENROUTER_API_KEY" in missing
    assert "missing" not in missing.lower() or "OPENROUTER_API_KEY" in missing
    assert "openai/gpt-4o-mini" in missing

    http_status = redact_error("ProviderError: upstream returned HTTP 429 rate limit")
    assert "HTTP 429" in http_status
    assert "rate limit" in http_status

    timeout = redact_error("TimeoutError: request timed out after 15s")
    assert "TimeoutError" in timeout
    assert "timed out" in timeout

    bearer = redact_error("RuntimeError: Authorization: Bearer sk-live-supersecret123456789")
    assert "sk-live-supersecret123456789" not in bearer
    assert "Bearer [REDACTED]" in bearer
    assert "RuntimeError" in bearer

    api_key = redact_error("Error: api_key=sk-secret987654321 leaked")
    assert "sk-secret987654321" not in api_key
    assert "api_key=[REDACTED]" in api_key
