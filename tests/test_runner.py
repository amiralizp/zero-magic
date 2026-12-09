from __future__ import annotations

import subprocess
from types import SimpleNamespace

from app.schemas.actors import ActorRole
from app.schemas.cards import Stage
from app.worker import runner
from tests.helpers import create_card, headers, move


class DummyProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _ready_agent_card(client):
    card = create_card(client)
    # assign to agent and move to ready
    r = client.put(
        f"/api/v1/cards/{card['id']}/assignee",
        headers=headers("human:ada"),
        json={"assignee_id": "agent:builder"},
    )
    assert r.status_code == 200, r.text
    move(client, card["id"], "ready", actor="human:ada")
    return card["id"]


def test_runner_uses_worktree_and_keeps_building_when_no_changes(monkeypatch, client, app):
    store = app.state.store
    card_id = _ready_agent_card(client)

    calls = []

    def fake_git(repo_root, args, timeout=60, *, check=False, env=None):
        calls.append((str(repo_root), list(args), check))
        # rev-parse HEAD
        if args[:2] == ["rev-parse", "HEAD"]:
            return DummyProc(0, stdout="abc123\n")
        # worktree add
        if args[:2] == ["worktree", "add"]:
            return DummyProc(0)
        # status --porcelain => no changes
        if args[:2] == ["status", "--porcelain"]:
            return DummyProc(0, stdout="")
        # worktree remove
        if args[:2] == ["worktree", "remove"]:
            return DummyProc(0)
        return DummyProc(0)

    def fake_run(cmd, cwd=None, capture_output=True, text=True, timeout=None, check=False, env=None):
        calls.append((str(cwd), list(cmd), False))
        # opencode run
        if cmd and cmd[0] == "opencode":
            return DummyProc(0, stdout="ok")
        # pytest
        return DummyProc(0, stdout="pass")

    monkeypatch.setattr(runner, "_git", fake_git)
    monkeypatch.setattr(runner.subprocess, "run", fake_run)

    result = runner.run_card(store, app.state.settings, card_id=card_id, repo_root="C:/repo", opencode_cmd="opencode")

    assert result.status == Stage.BUILDING.value
    assert result.detail == "no_changes"

    # ensure worktree was used (no checkout of caller branch)
    assert not any(args[:1] == ["checkout"] for _, args, _ in calls if isinstance(args, list))
    worktree_adds = [args for _, args, _ in calls if isinstance(args, list) and args[:2] == ["worktree", "add"]]
    assert len(worktree_adds) == 1
    # opencode ran in worktree cwd, not repo root
    opencode_calls = [c for c in calls if isinstance(c[1], list) and c[1][:2] == ["opencode", "run"]]
    assert len(opencode_calls) == 1
    assert opencode_calls[0][0] != "C:/repo"

    # card stayed in building
    card = store.get_card(card_id)
    assert card is not None
    assert card.stage == Stage.BUILDING
