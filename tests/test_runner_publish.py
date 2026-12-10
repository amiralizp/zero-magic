from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path

import httpx

from app.worker.runner import run_card
from tests.helpers import AGENT, HUMAN, card_payload, headers, make_client, move


def _setup_ready_agent_card(client):
    created = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload())
    assert created.status_code == 201
    card_id = created.json()["id"]
    moved = move(client, card_id, "ready")
    assert moved["stage"] == "ready"
    store = client.app.state.store
    from app.schemas.actors import Actor, ActorRole
    from app.services.cards import assign_card

    assign_card(store, Actor(id=HUMAN, role=ActorRole.HUMAN, display_name="Ada"), card_id, AGENT)
    return card_id


def _git_ok(cmd):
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
    return None


def _settings(client, **overrides):
    return replace(client.app.state.settings, **overrides)


def test_publish_pushes_branch_creates_pr_and_posts_pr_url(monkeypatch, tmp_path: Path):
    client = make_client()
    card_id = _setup_ready_agent_card(client)
    settings = _settings(
        client,
        runner_github_token="ghs_secret_token",
        runner_github_repo="acme/widgets",
        runner_github_base_branch="main",
        runner_github_api_base="https://api.github.test",
    )

    seen_envs: list[dict[str, str] | None] = []
    seen_opencode_envs: list[dict[str, str] | None] = []
    seen_pytest_envs: list[dict[str, str] | None] = []
    push_calls: list[dict] = []
    pr_payload: dict = {}

    def fake_run(cmd, *args, **kwargs):
        env = kwargs.get("env")
        seen_envs.append(env)
        if cmd and cmd[0] == "git" and len(cmd) > 1 and cmd[1] == "push":
            push_calls.append({"cmd": list(cmd), "env": env, "cwd": kwargs.get("cwd")})
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        git = _git_ok(cmd)
        if git is not None:
            return git
        if cmd and cmd[0] == "opencode":
            seen_opencode_envs.append(env)
            return subprocess.CompletedProcess(cmd, 0, stdout="done\n", stderr="")
        if len(cmd) >= 3 and cmd[1:3] == ["-m", "pytest"]:
            seen_pytest_envs.append(env)
            return subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    def fake_post(url, json=None, headers=None, timeout=None):
        pr_payload["url"] = url
        pr_payload["json"] = json
        pr_payload["headers"] = headers
        return httpx.Response(201, json={"html_url": "https://github.com/acme/widgets/pull/42"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(httpx, "post", fake_post)

    result = run_card(client.app.state.store, settings, card_id, repo_root=tmp_path)

    assert result.status == "checks"
    assert result.pr_url == "https://github.com/acme/widgets/pull/42"
    assert len(push_calls) == 1
    push_cmd = push_calls[0]["cmd"]
    assert push_cmd[:2] == ["git", "push"]
    # No raw token in remote URL/args
    assert all("ghs_secret_token" not in str(part) for part in push_cmd)
    assert any("https://github.com/acme/widgets.git" in str(part) for part in push_cmd)

    assert pr_payload["url"] == "https://api.github.test/repos/acme/widgets/pulls"
    assert pr_payload["json"]["head"] == f"card/{card_id}"
    assert pr_payload["json"]["base"] == "main"
    assert card_id in pr_payload["json"]["title"]
    assert "Acceptance criteria" in pr_payload["json"]["body"]
    assert "app/x.py" in pr_payload["json"]["body"]

    # Token must never be in opencode/pytest subprocess env.
    assert seen_opencode_envs, "opencode was not invoked"
    assert seen_pytest_envs, "pytest was not invoked"
    for env in [*seen_opencode_envs, *seen_pytest_envs]:
        assert isinstance(env, dict)
        assert "RUNNER_GITHUB_TOKEN" not in env
        assert "GITHUB_TOKEN" not in env
        assert "GANTRY_GIT_TOKEN" not in env
        assert "ghs_secret_token" not in " ".join(f"{k}={v}" for k, v in env.items())

    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN)).json()["items"]
    assert any("https://github.com/acme/widgets/pull/42" in c["body"] for c in comments)


def test_publish_failure_is_fail_closed_and_redacts_token(monkeypatch, tmp_path: Path):
    client = make_client()
    card_id = _setup_ready_agent_card(client)
    settings = _settings(
        client,
        runner_github_token="ghs_secret_token",
        runner_github_repo="acme/widgets",
        runner_github_base_branch="main",
        runner_github_api_base="https://api.github.test",
    )

    def fake_run(cmd, *args, **kwargs):
        if cmd and cmd[0] == "git" and len(cmd) > 1 and cmd[1] == "push":
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="fatal: auth failed for https://ghs_secret_token@github.com/acme/widgets.git")
        git = _git_ok(cmd)
        if git is not None:
            return git
        if cmd and cmd[0] == "opencode":
            return subprocess.CompletedProcess(cmd, 0, stdout="done\n", stderr="")
        if len(cmd) >= 3 and cmd[1:3] == ["-m", "pytest"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_card(client.app.state.store, settings, card_id, repo_root=tmp_path)

    assert result.status == "building"
    assert result.detail == "publish_failed"
    card = client.get(f"/api/v1/cards/{card_id}", headers=headers(HUMAN)).json()
    assert card["stage"] == "building"
    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN)).json()["items"]
    bodies = "\n".join(c["body"] for c in comments)
    assert "ghs_secret_token" not in bodies
    assert "[REDACTED]" in bodies or "publish" in bodies.lower()


def test_publish_pr_api_failure_is_fail_closed(monkeypatch, tmp_path: Path):
    client = make_client()
    card_id = _setup_ready_agent_card(client)
    settings = _settings(
        client,
        runner_github_token="ghs_secret_token",
        runner_github_repo="acme/widgets",
        runner_github_base_branch="main",
        runner_github_api_base="https://api.github.test",
    )

    def fake_run(cmd, *args, **kwargs):
        if cmd and cmd[0] == "git" and len(cmd) > 1 and cmd[1] == "push":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        git = _git_ok(cmd)
        if git is not None:
            return git
        if cmd and cmd[0] == "opencode":
            return subprocess.CompletedProcess(cmd, 0, stdout="done\n", stderr="")
        if len(cmd) >= 3 and cmd[1:3] == ["-m", "pytest"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    def fake_post(url, json=None, headers=None, timeout=None):
        return httpx.Response(500, text="server error token=ghs_secret_token", request=httpx.Request("POST", url))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(httpx, "post", fake_post)

    result = run_card(client.app.state.store, settings, card_id, repo_root=tmp_path)
    assert result.status == "building"
    assert result.detail == "publish_failed"
    comments = client.get(f"/api/v1/cards/{card_id}/comments", headers=headers(HUMAN)).json()["items"]
    bodies = "\n".join(c["body"] for c in comments)
    assert "ghs_secret_token" not in bodies
