"""End-to-end multi-agent RBAC and lifecycle checks.

Covers seeded human/agent actors working through the real API with
actual backend rules (no mocked business logic).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import (
    AGENT,
    HUMAN,
    HUMAN2,
    HUMAN3,
    card_payload,
    create_card,
    create_prd,
    headers,
)

AGENT1 = "agent:builder"
AGENT2 = "agent:reviewer"
AGENT3 = "agent:planner"


def _move(client: TestClient, card_id: str, to_stage: str, actor: str):
    return client.post(
        f"/api/v1/cards/{card_id}/transition",
        headers=headers(actor),
        json={"to_stage": to_stage},
    )


def test_full_multi_agent_lifecycle_happy_path_and_guardrails(client: TestClient) -> None:
    # 1) Human admin (ada) creates a card in spec and transitions it spec -> ready.
    create = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload(title="Agent E2E card"))
    assert create.status_code == 201
    card = create.json()
    card_id = card["id"]
    assert card["stage"] == "spec"
    assert card["created_by"]["id"] == HUMAN
    assert card["created_by"]["is_admin"] is True

    to_ready = _move(client, card_id, "ready", HUMAN)
    assert to_ready.status_code == 200
    assert to_ready.json()["stage"] == "ready"

    # 2) Agent 1 claims the card (READY -> BUILDING via claim), adds a progress comment,
    # and submits building -> checks.
    claimed = client.post(f"/api/v1/cards/{card_id}/claim", headers=headers(AGENT1))
    assert claimed.status_code == 200
    claimed_body = claimed.json()
    assert claimed_body["stage"] == "building"
    assert claimed_body["assignee"]["id"] == AGENT1

    comment = client.post(
        f"/api/v1/cards/{card_id}/comments",
        headers=headers(AGENT1),
        json={"body": "Builder started and is implementing."},
    )
    assert comment.status_code == 201
    assert comment.json()["author"]["id"] == AGENT1

    to_checks = _move(client, card_id, "checks", AGENT1)
    assert to_checks.status_code == 200
    assert to_checks.json()["stage"] == "checks"

    # 3) Agent 2 (different agent) attempts to transition/edit/re-claim card assigned to Agent 1.
    # Transition attempt by a different agent is rejected. From CHECKS the legal edges are human-only,
    # so backend rejects as agent_not_allowed for human-only transitions (actual service code).
    agent2_transition = _move(client, card_id, "validation", AGENT2)
    assert agent2_transition.status_code == 403
    assert agent2_transition.json()["error"]["code"] == "agent_not_allowed"

    # Agent edit (PATCH) is human-only per backend rule.
    agent2_edit = client.patch(
        f"/api/v1/cards/{card_id}",
        headers=headers(AGENT2),
        json={"title": "hijacked"},
    )
    assert agent2_edit.status_code == 403
    assert agent2_edit.json()["error"]["code"] == "human_only"

    # Re-claim by another agent is rejected (not READY/claimable now).
    agent2_claim = client.post(f"/api/v1/cards/{card_id}/claim", headers=headers(AGENT2))
    assert agent2_claim.status_code == 409
    assert agent2_claim.json()["error"]["code"] in {"card_already_claimed", "invalid_transition"}

    # 4) Agent 1 and Agent 3 attempt human-only actions.
    # Human-only transition on current card (checks -> validation is a human-only legal edge).
    for agent in (AGENT1, AGENT3):
        r = _move(client, card_id, "validation", agent)
        assert r.status_code == 403
        assert r.json()["error"]["code"] in {"human_only", "not_assignee", "agent_not_allowed"}

    # Human-only transition spec -> ready on a fresh spec card.
    spec_card = create_card(client, actor=HUMAN, title="Spec guardrail card")
    for agent in (AGENT1, AGENT3):
        r = _move(client, spec_card["id"], "ready", agent)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "agent_not_allowed"

    # Human-only transition validation -> done on a validation card.
    val_card = create_card(client, actor=HUMAN, title="Validation guardrail card")
    assert _move(client, val_card["id"], "ready", HUMAN).status_code == 200
    assert _move(client, val_card["id"], "building", HUMAN).status_code == 200
    assert _move(client, val_card["id"], "checks", HUMAN).status_code == 200
    assert _move(client, val_card["id"], "validation", HUMAN2).status_code == 200
    for agent in (AGENT1, AGENT3):
        r = _move(client, val_card["id"], "done", agent)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "agent_not_allowed"

    # Agents cannot create cards or trigger PRD breakdown; cannot create admin invites.
    for agent in (AGENT1, AGENT3):
        create_attempt = client.post("/api/v1/cards", headers=headers(agent), json=card_payload(title=f"{agent} no-create"))
        assert create_attempt.status_code == 403
        assert create_attempt.json()["error"]["code"] == "human_only"

        prd = create_prd(client, actor=HUMAN)
        breakdown = client.post(
            f"/api/v1/prds/{prd['id']}/breakdown",
            headers=headers(agent),
            json={"prompt_version": "v2"},
        )
        assert breakdown.status_code == 403
        assert breakdown.json()["error"]["code"] == "human_only"

        invite = client.post(
            "/api/v1/auth/invites",
            headers=headers(agent),
            json={"role": "human", "is_admin": False, "expires_in_hours": 24},
        )
        assert invite.status_code == 403
        assert invite.json()["error"]["code"] == "admin_only"

    # 5) Human (grace) moves checks -> validation, then approves validation -> done.
    to_validation = _move(client, card_id, "validation", HUMAN2)
    assert to_validation.status_code == 200
    assert to_validation.json()["stage"] == "validation"

    to_done = _move(client, card_id, "done", HUMAN2)
    assert to_done.status_code == 200
    done = to_done.json()
    assert done["stage"] == "done"
    assert done["assignee"]["id"] == AGENT1


def test_no_self_validation_rule(client: TestClient) -> None:
    # Human (ada) creates and builds the card themselves, so they cannot validate it to done.
    create = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload(title="No self validation"))
    assert create.status_code == 201
    card_id = create.json()["id"]

    assert _move(client, card_id, "ready", HUMAN).status_code == 200
    # Ada performs the build transition, which marks built_by=ada.
    assert _move(client, card_id, "building", HUMAN).status_code == 200
    assert _move(client, card_id, "checks", HUMAN).status_code == 200
    assert _move(client, card_id, "validation", HUMAN2).status_code == 200

    # Ada (builder) cannot validate own card to done.
    self_validate = _move(client, card_id, "done", HUMAN)
    assert self_validate.status_code == 403
    assert self_validate.json()["error"]["code"] == "self_validation_blocked"

    # A different human (grace) can approve it.
    approved = _move(client, card_id, "done", HUMAN2)
    assert approved.status_code == 200
    body = approved.json()
    assert body["stage"] == "done"
    assert body["assignee"]["id"] == HUMAN  # ada claimed/build ownership when moving to building
