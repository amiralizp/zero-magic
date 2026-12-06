"""Worker runner: claim ready agent card, run opencode, transition or fail closed."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.helpers import AGENT, HUMAN, card_payload, headers, make_client, move


def _setup_ready_agent_card(client, *, assign: bool = True):
    created = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload())
    assert created.status_code == 201
    card_id = created.json()["id"]
    moved = move(client, card_id, "ready")
    assert moved["stage"] == "ready"
    if assign:
        # assign via service-level store through client app
        store = client.app.state.store
        from app.schemas.actors import Actor, ActorRole
        from app.services.cards import assign_card

        human = Actor(id=HUMAN, role=ActorRole.HUMAN, display_name="Ada")
        assign_card(store, human, card_id, AGENT)
    return card_id


def test_runner_happy_path_moves_to_checks_and_posts_summary(monkeypatch, tmp_path: Path):
    from app.worker.runner import run_card

    client = make_client()
    card_id = _setup_ready_agent_card(client)

    calls: list[list[str]] = []

    def fake_run(cmd, *args, **kwargs):
        calls.append(list(cmd))
        # git commands (worktree flow)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")
        if cmd[:3] == ["git", "worktree", "add"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=" M app/x.py\n", stderr="")
        if cmd[:2] == ["git", "add"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if len(cmd) >= 3 and cmd[0] == "git" and "commit" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="[card/x] msg\n", stderr="")
        if cmd[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="app/x.py\n", stderr="")
        if cmd[:3] == ["git", "worktree", "remove"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        # opencode
        if cmd and cmd[0] == "opencode":
            return subprocess.CompletedProcess(cmd, 0, stdout="done\n", stderr="")
        # pytest
        if len(cmd) >= 3 and cmd[1:3] == ["-m", "pytest"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_card(
        client.app.state.store,
        client.app.state.settings,
        card_id,
        repo_root=tmp_path,
    )

    assert result.status == "checks"
    card = client.get(f"/api/v1/cards/{card_id}", headers=headers(HUMAN))
    assert card.status_code == 200
    assert card.json()["stage"] == "checks"

    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN))
    assert comments.status_code == 200
    bodies = [c["body"] for c in comments.json()["items"]]
    assert any("summary" in b.lower() or "branch" in b.lower() for b in bodies)
    assert any("card/" in b for b in bodies)
    assert any(c[0] == "opencode" for c in calls)
    # N-2: no checkout of caller branch
    assert not any(c[:2] == ["git", "checkout"] for c in calls)
    assert any(c[:3] == ["git", "worktree", "add"] for c in calls)


def test_runner_failure_fails_closed_and_posts_error(monkeypatch, tmp_path: Path):
    from app.worker.runner import run_card

    client = make_client()
    card_id = _setup_ready_agent_card(client)

    def fake_run(cmd, *args, **kwargs):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")
        if cmd[:3] == ["git", "worktree", "add"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")
        if cmd[:3] == ["git", "worktree", "remove"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd and cmd[0] == "opencode":
            return subprocess.CompletedProcess(cmd, 2, stdout="", stderr="boom")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_card(
        client.app.state.store,
        client.app.state.settings,
        card_id,
        repo_root=tmp_path,
    )

    assert result.status != "checks"
    card = client.get(f"/api/v1/cards/{card_id}", headers=headers(HUMAN))
    assert card.status_code == 200
    assert card.json()["stage"] == "building"

    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN))
    bodies = [c["body"] for c in comments.json()["items"]]
    assert any("error" in b.lower() or "fail" in b.lower() for b in bodies)


def test_runner_timeout_fails_closed_and_posts_error(monkeypatch, tmp_path: Path):
    from app.worker.runner import run_card

    client = make_client()
    card_id = _setup_ready_agent_card(client)

    def fake_run(cmd, *args, **kwargs):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")
        if cmd[:3] == ["git", "worktree", "add"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")
        if cmd[:3] == ["git", "worktree", "remove"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd and cmd[0] == "opencode":
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1))
        return subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_card(
        client.app.state.store,
        client.app.state.settings,
        card_id,
        repo_root=tmp_path,
    )

    assert result.status != "checks"
    card = client.get(f"/api/v1/cards/{card_id}", headers=headers(HUMAN))
    assert card.json()["stage"] == "building"
    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN))
    bodies = [c["body"] for c in comments.json()["items"]]
    assert any("timeout" in b.lower() or "timed out" in b.lower() or "error" in b.lower() for b in bodies)
