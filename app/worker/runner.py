"""Run an agent-assigned ready card through opencode headlessly."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from app.domain_errors import AppError
from app.repositories.factory import Repository
from app.schemas.actors import Actor, ActorRole
from app.schemas.cards import Stage, TransitionRequest
from app.services import cards as card_service


@dataclass
class RunResult:
    card_id: str
    status: str
    branch: str | None = None
    detail: str | None = None


def _find_ready_agent_card(store: Repository) -> str:
    records, _ = card_service.list_cards(store, stage=Stage.READY, limit=100)
    for rec in records:
        if not rec.assignee_id:
            continue
        actor = store.get_actor(rec.assignee_id)
        if actor is not None and actor.role is ActorRole.AGENT:
            return rec.id
    raise AppError(404, "card_not_found", "No ready card assigned to an agent was found.")


def _git(repo_root: Path, args: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _comment(store: Repository, actor: Actor, card_id: str, body: str) -> None:
    card_service.add_comment(store, actor, card_id, body)


def run_card(
    store: Repository,
    settings,
    card_id: str | None = None,
    *,
    repo_root: str | Path | None = None,
    opencode_cmd: str = "opencode",
    timeout_seconds: int = 300,
) -> RunResult:
    root = Path(repo_root) if repo_root is not None else Path.cwd()
    card_id = card_id or _find_ready_agent_card(store)
    card = card_service.get_card_or_404(store, card_id)

    if card.stage is not Stage.READY:
        raise AppError(409, "invalid_transition", "Runner can only start from a ready card.")

    assignee = store.get_actor(card.assignee_id) if card.assignee_id else None
    if assignee is None or assignee.role is not ActorRole.AGENT:
        raise AppError(409, "agent_not_assigned", "Card must be assigned to an agent actor.")

    claimed = card_service.claim_card(store, assignee, card_id)
    branch = f"card/{card_id}"

    try:
        _git(root, ["checkout", "-B", branch, "HEAD"])
    except Exception as exc:
        _comment(store, assignee, card_id, f"Runner error: failed to create branch {branch}: {exc}")
        return RunResult(card_id=card_id, status=claimed.stage.value, branch=branch, detail=str(exc))

    prompt = (
        f"Title: {claimed.title}\n"
        f"Goal: {claimed.goal}\n"
        f"Acceptance criteria:\n"
        + "\n".join(f"- {c}" for c in claimed.acceptance_criteria)
    )

    started = time.monotonic()
    try:
        proc = subprocess.run(
            [opencode_cmd, "run", prompt],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        duration = time.monotonic() - started
        _comment(
            store,
            assignee,
            card_id,
            "Runner error: opencode timed out\n"
            f"branch: {branch}\n"
            f"timeout_seconds: {timeout_seconds}\n"
            f"duration_seconds: {duration:.2f}\n"
            f"detail: {exc}",
        )
        return RunResult(card_id=card_id, status=Stage.BUILDING.value, branch=branch, detail="timeout")

    duration = time.monotonic() - started
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        err = err[:1000]
        _comment(
            store,
            assignee,
            card_id,
            "Runner error: opencode failed\n"
            f"branch: {branch}\n"
            f"exit_code: {proc.returncode}\n"
            f"duration_seconds: {duration:.2f}\n"
            f"error: {err}",
        )
        return RunResult(card_id=card_id, status=Stage.BUILDING.value, branch=branch, detail="opencode_failed")

    # Best-effort push / PR metadata preparation
    push = _git(root, ["push", "-u", "origin", branch], timeout=120)
    diff = _git(root, ["diff", "--stat", "HEAD~1..HEAD"], timeout=60)
    files_changed = (diff.stdout or "").strip() or "(unknown)"
    push_status = "pushed" if push.returncode == 0 else "push_skipped"

    try:
        card_service.transition_card(
            store,
            assignee,
            card_id,
            TransitionRequest(to_stage=Stage.CHECKS),
        )
        final_stage = Stage.CHECKS.value
    except AppError as exc:
        _comment(
            store,
            assignee,
            card_id,
            "Runner error: could not transition to checks\n"
            f"branch: {branch}\n"
            f"error: {exc.code}: {exc.message}",
        )
        return RunResult(card_id=card_id, status=Stage.BUILDING.value, branch=branch, detail=exc.code)

    _comment(
        store,
        assignee,
        card_id,
        "Runner summary\n"
        f"branch: {branch}\n"
        f"status: {push_status}\n"
        f"files_changed:\n{files_changed}\n"
        f"test_status: not_run\n"
        f"duration_seconds: {duration:.2f}",
    )
    return RunResult(card_id=card_id, status=final_stage, branch=branch, detail="ok")
