"""Structured audit logging for mutating actions (OWASP A09)."""

from __future__ import annotations

import json
import logging

import jwt

from tests.helpers import HUMAN, card_payload, headers, make_client, move


def _audit_records(caplog):
    records = []
    for rec in caplog.records:
        msg = rec.getMessage()
        try:
            payload = json.loads(msg)
        except Exception:
            continue
        if isinstance(payload, dict) and payload.get("action"):
            records.append(payload)
    return records


def test_move_and_delete_emit_structured_audit_logs(caplog):
    client = make_client()
    caplog.set_level(logging.INFO)
    caplog.clear()

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "human:ada", "password": "test-human-password-not-a-secret"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    jti = claims.get("jti")
    assert jti
    auth = {"Authorization": f"Bearer {token}"}

    created = client.post("/api/v1/cards", headers=auth, json=card_payload())
    assert created.status_code == 201
    card_id = created.json()["id"]

    caplog.clear()
    moved = client.post(
        f"/api/v1/cards/{card_id}/transition",
        headers=auth,
        json={"to_stage": "ready"},
    )
    assert moved.status_code == 200
    deleted = client.delete(f"/api/v1/cards/{card_id}", headers=auth)
    assert deleted.status_code == 204

    records = _audit_records(caplog)
    actions = [r.get("action") for r in records]
    assert "card.transitioned" in actions or "card.moved" in actions
    assert "card.deleted" in actions

    for r in records:
        if r.get("action") in {"card.transitioned", "card.moved", "card.deleted"}:
            assert r.get("actor_id") == HUMAN
            assert r.get("token_id") == jti
            assert r.get("resource_type") == "card"
            assert r.get("resource_id") == card_id
            assert r.get("timestamp")


def test_no_secrets_in_emitted_logs(caplog, monkeypatch):
    secret = "super-secret-jwt-key-for-tests-1234567890"
    monkeypatch.setenv("JWT_SECRET", secret)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_secret_key")
    client = make_client()
    caplog.set_level(logging.INFO)
    caplog.clear()

    login = client.post("/api/v1/auth/login", json={"username": "human:ada", "password": "test-human-password-not-a-secret"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    created = client.post("/api/v1/cards", headers=headers(HUMAN), json=card_payload())
    card_id = created.json()["id"]
    move(client, card_id, "ready")
    client.delete(f"/api/v1/cards/{card_id}", headers=headers(HUMAN))

    blob = "\n".join(rec.getMessage() for rec in caplog.records)
    assert token not in blob
    assert "test-human-password-not-a-secret" not in blob
    assert secret not in blob
    assert "gsk_test_secret_key" not in blob
