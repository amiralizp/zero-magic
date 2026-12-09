from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.auth import bootstrap_users, hash_password
from tests.helpers import (
    HUMAN,
    HUMAN2,
    AGENT,
    TEST_AGENT_PASSWORD,
    TEST_HUMAN_PASSWORD,
    TEST_JWT_SECRET,
    build_test_app,
    headers,
    make_client,
)


def _make_prod_settings(**overrides):
    base = dict(
        environment="production",
        jwt_secret=TEST_JWT_SECRET,
        token_ttl_seconds=3600,
    )
    base.update(overrides)
    return Settings(**base)


def test_change_password_success():
    client = make_client()
    r = client.post(
        "/api/v1/auth/change-password",
        headers=headers(HUMAN),
        json={"current_password": TEST_HUMAN_PASSWORD, "new_password": "new-strong-password-123"},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True

    # old password should fail, new should work
    bad = client.post("/api/v1/auth/login", json={"username": "human:ada", "password": TEST_HUMAN_PASSWORD})
    assert bad.status_code == 401
    ok = client.post("/api/v1/auth/login", json={"username": "human:ada", "password": "new-strong-password-123"})
    assert ok.status_code == 200
    assert "access_token" in ok.json()


def test_change_password_wrong_current_password():
    client = make_client()
    r = client.post(
        "/api/v1/auth/change-password",
        headers=headers(HUMAN),
        json={"current_password": "wrong-password", "new_password": "new-strong-password-123"},
    )
    assert r.status_code == 400
    body = r.json()
    assert body["error"]["code"] == "invalid_current_password"


def test_invite_create_admin_only():
    client = make_client()

    # non-admin human (grace) should be forbidden
    r_forbidden = client.post(
        "/api/v1/auth/invites",
        headers=headers(HUMAN2),
        json={"role": "human", "is_admin": False, "expires_in_hours": 48},
    )
    assert r_forbidden.status_code == 403

    # admin (ada) should succeed
    r_ok = client.post(
        "/api/v1/auth/invites",
        headers=headers(HUMAN),
        json={"role": "human", "is_admin": False, "expires_in_hours": 48},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["token"]
    assert body["invite_id"].startswith("inv_")
    assert body["role"] == "human"
    assert body["is_admin"] is False


def test_invite_accept_success_and_single_use_replay_rejected():
    client = make_client()
    inv = client.post(
        "/api/v1/auth/invites",
        headers=headers(HUMAN),
        json={"role": "human", "is_admin": False, "expires_in_hours": 48},
    )
    assert inv.status_code == 200
    token = inv.json()["token"]

    accept = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "newhuman", "display_name": "New Human", "password": "strong-password-123"},
    )
    assert accept.status_code == 200
    body = accept.json()
    assert body["ok"] is True
    assert body["username"] == "newhuman"
    assert body["role"] == "human"
    assert body["is_admin"] is False

    # replay should be rejected
    replay = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "other", "display_name": "Other", "password": "strong-password-123"},
    )
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "invite_used"

    # invited user can log in
    login = client.post("/api/v1/auth/login", json={"username": "newhuman", "password": "strong-password-123"})
    assert login.status_code == 200


def test_invite_expired_token_rejected():
    client = make_client()
    inv = client.post(
        "/api/v1/auth/invites",
        headers=headers(HUMAN),
        json={"role": "human", "is_admin": False, "expires_in_hours": 1},
    )
    assert inv.status_code == 200
    token = inv.json()["token"]
    invite_id = inv.json()["invite_id"]

    # expire it directly in store
    store = client.app.state.store
    inv_rec = store.get_invite_by_token_hash(__import__("hashlib").sha256(token.encode("utf-8")).hexdigest())
    assert inv_rec is not None
    # memory/postgres repos store dataclass-like records; use mark/replace via direct mutation path
    # easiest: update via internal dict for memory; for postgres use SQL
    if hasattr(store, "invites"):
        old = store.invites[invite_id]
        store.invites[invite_id] = type(old)(
            id=old.id, token_hash=old.token_hash, role=old.role, is_admin=old.is_admin,
            created_by=old.created_by, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            used_at=old.used_at, used_by=old.used_by, created_at=old.created_at,
        )
    else:
        from sqlalchemy import text
        with store._conn() as conn:
            conn.execute(text("UPDATE invites SET expires_at = :e WHERE id = :id"), {"e": datetime.now(timezone.utc) - timedelta(minutes=1), "id": invite_id})
            conn.commit()

    r = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "late", "display_name": "Late", "password": "strong-password-123"},
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invite_expired"


def test_production_fails_fast_on_missing_or_weak_jwt_secret():
    with pytest.raises(RuntimeError):
        create_app(settings=_make_prod_settings(jwt_secret=""))
    with pytest.raises(RuntimeError):
        create_app(settings=_make_prod_settings(jwt_secret="replace-with-at-least-32-random-characters"))
    with pytest.raises(RuntimeError):
        create_app(settings=_make_prod_settings(jwt_secret="short-secret"))


def test_production_does_not_auto_seed_demo_users():
    # production + no db uses memory repo; create_app should not auto-bootstrap demo users
    app = create_app(settings=_make_prod_settings(database_url=""))
    store = app.state.store
    assert store.get_user_by_username("human:ada") is None
    assert store.get_user_by_username("human:grace") is None
    assert store.get_user_by_username("human:linus") is None


def test_change_password_rejects_whitespace_only_or_invisible_only_new_password():
    client = make_client()

    spaces = client.post(
        "/api/v1/auth/change-password",
        headers=headers(HUMAN),
        json={"current_password": TEST_HUMAN_PASSWORD, "new_password": "        "},
    )
    assert spaces.status_code == 422
    assert spaces.json()["error"]["code"] == "invalid_payload"

    invisible = "\u200b" * 8
    inv = client.post(
        "/api/v1/auth/change-password",
        headers=headers(HUMAN),
        json={"current_password": TEST_HUMAN_PASSWORD, "new_password": invisible},
    )
    assert inv.status_code == 422
    assert inv.json()["error"]["code"] == "invalid_payload"

    # original password still works
    ok = client.post("/api/v1/auth/login", json={"username": "human:ada", "password": TEST_HUMAN_PASSWORD})
    assert ok.status_code == 200


def test_accept_invite_rejects_whitespace_only_password_and_invisible_display_name():
    client = make_client()
    inv = client.post(
        "/api/v1/auth/invites",
        headers=headers(HUMAN),
        json={"role": "human", "is_admin": False, "expires_in_hours": 48},
    )
    assert inv.status_code == 200
    token = inv.json()["token"]

    bad_password = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "newhuman1", "display_name": "New Human", "password": "        "},
    )
    assert bad_password.status_code == 422
    assert bad_password.json()["error"]["code"] == "invalid_payload"

    bad_name = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "newhuman2", "display_name": "\u200b\u200c\u200d", "password": "strong-password-123"},
    )
    assert bad_name.status_code == 422
    assert bad_name.json()["error"]["code"] == "invalid_payload"

    # token should still be usable after invalid payload attempts
    ok = client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "username": "newhuman3", "display_name": "New Human", "password": "strong-password-123"},
    )
    assert ok.status_code == 200
