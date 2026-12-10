from __future__ import annotations

from app.schemas.actors import ActorRole
from app.services import cards as card_service
from app.worker import loop
from app.worker.runner import RunResult
from tests.helpers import AGENT, HUMAN, card_payload, headers, make_client, move


def _assign(client, card_id: str, assignee_id: str):
    store = client.app.state.store
    human = card_service.get_actor(store, HUMAN)
    assert human is not None
    return card_service.assign_card(store, human, card_id, assignee_id)


def _create_ready_card(client, *, assign_to: str | None):
    created = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload())
    assert created.status_code == 201
    card_id = created.json()["id"]
    moved = move(client, card_id, "ready")
    assert moved["stage"] == "ready"
    if assign_to is not None:
        _assign(client, card_id, assign_to)
    return card_id


def test_poll_selection_picks_ready_agent_cards_only(monkeypatch):
    client = make_client()
    agent_ready = _create_ready_card(client, assign_to=AGENT)
    _create_ready_card(client, assign_to=None)  # unassigned ready
    _create_ready_card(client, assign_to=HUMAN)  # human-assigned ready

    # non-ready card assigned to agent should be ignored
    created = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload(title="Building card"))
    assert created.status_code == 201
    building_id = created.json()["id"]
    _assign(client, building_id, AGENT)
    # leave in spec (non-ready)

    seen: list[str] = []

    def fake_run_card(store, settings, card_id=None, **kwargs):
        seen.append(card_id)
        return RunResult(card_id=card_id, status="building", detail="fake")

    monkeypatch.setattr(loop, "run_card", fake_run_card)

    results = loop.poll_once(client.app.state.store, client.app.state.settings, repo_root=".")

    assert seen == [agent_ready]
    assert len(results) == 1
    assert results[0].card_id == agent_ready


def test_run_loop_once_runs_single_pass(monkeypatch):
    client = make_client()
    card_id = _create_ready_card(client, assign_to=AGENT)
    calls = {"n": 0}

    def fake_poll_once(store, settings, **kwargs):
        calls["n"] += 1
        return [RunResult(card_id=card_id, status="checks", detail="ok")]

    monkeypatch.setattr(loop, "poll_once", fake_poll_once)
    results = loop.run_loop(client.app.state.store, client.app.state.settings, once=True, interval_seconds=0.01)
    assert calls["n"] == 1
    assert len(results) == 1
