"""Poll for ready agent-assigned cards and run them through the runner."""

from __future__ import annotations

import argparse
import signal
import time
from pathlib import Path

from app.domain_errors import AppError
from app.schemas.actors import ActorRole
from app.schemas.cards import Stage
from app.services import cards as card_service
from app.worker.runner import RunResult, run_card


def discover_ready_agent_card_ids(store) -> list[str]:
    """Return ready cards assigned to agent actors (service-layer only)."""
    records, _ = card_service.list_cards(store, stage=Stage.READY, limit=100)
    ready_agent_cards: list[str] = []
    for rec in records:
        if rec.stage is not Stage.READY or not rec.assignee_id:
            continue
        actor = card_service.get_actor(store, rec.assignee_id)
        if actor is not None and actor.role is ActorRole.AGENT:
            ready_agent_cards.append(rec.id)
    return ready_agent_cards


def poll_once(
    store,
    settings,
    *,
    repo_root: str | Path | None = None,
    opencode_cmd: str = "opencode",
) -> list[RunResult]:
    """Run one polling pass. Returns results for cards attempted in this pass."""
    results: list[RunResult] = []
    for card_id in discover_ready_agent_card_ids(store):
        try:
            results.append(
                run_card(
                    store,
                    settings,
                    card_id=card_id,
                    repo_root=repo_root,
                    opencode_cmd=opencode_cmd,
                )
            )
        except AppError as exc:
            # Card may have been claimed/changed between discovery and run; keep polling.
            results.append(RunResult(card_id=card_id, status="skipped", detail=exc.code))
    return results


def run_loop(
    store,
    settings,
    *,
    once: bool = False,
    interval_seconds: float | None = None,
    repo_root: str | Path | None = None,
    opencode_cmd: str = "opencode",
    stop_after: int | None = None,
) -> list[RunResult]:
    """Poll continuously (or once) until stopped."""
    interval = float(
        interval_seconds
        if interval_seconds is not None
        else getattr(settings, "runner_poll_interval_seconds", 10.0)
    )
    if interval <= 0:
        interval = 10.0

    stop = {"value": False}

    def _request_stop(_signum, _frame):
        stop["value"] = True

    previous = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, _request_stop)
        except Exception:
            # Some environments (threads/non-main) may not allow signal handlers.
            previous.pop(sig, None)

    all_results: list[RunResult] = []
    passes = 0
    try:
        while not stop["value"]:
            all_results.extend(
                poll_once(store, settings, repo_root=repo_root, opencode_cmd=opencode_cmd)
            )
            passes += 1
            if once or (stop_after is not None and passes >= stop_after):
                break
            # Sleep in small increments for responsive shutdown.
            deadline = time.monotonic() + interval
            while not stop["value"] and time.monotonic() < deadline:
                time.sleep(min(0.2, interval))
    finally:
        for sig, handler in previous.items():
            try:
                signal.signal(sig, handler)
            except Exception:
                pass
    return all_results


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Gantry agent worker loop.")
    parser.add_argument("--once", action="store_true", help="Run one poll pass and exit.")
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=None,
        help="Polling interval seconds (default: RUNNER_POLL_INTERVAL_SECONDS).",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Repository root for runner worktrees (default: current working directory).",
    )
    parser.add_argument(
        "--opencode-cmd",
        default="opencode",
        help="Opencode command (default: opencode).",
    )
    return parser
