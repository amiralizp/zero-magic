"""Behavior-lock tests for health, actors and meta endpoints (S8.4).

These tests pin the current behavior so the S8.4 refactor (injecting the
store dependency into meta endpoints) cannot change responses.
"""

from __future__ import annotations

from tests.helpers import make_client


def test_health_status_and_keys(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "0.3.0"
    assert payload["storage"] == "memory"
    assert set(payload.keys()) == {"status", "version", "environment", "storage"}


def test_actors_list_shape(client):
    response = client.get("/api/v1/actors")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 6
    assert len(payload["items"]) == 6
    assert set(payload.keys()) == {"items", "total"}
    for actor in payload["items"]:
        assert set(actor.keys()) == {"id", "display_name", "role", "is_admin"}


def test_meta_top_level_keys(client):
    response = client.get("/api/v1/meta")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {
        "stages",
        "transitions",
        "human_only_transitions",
        "models",
        "default_models",
        "prompt_versions",
        "limits",
    }

def test_health_trimmed_in_production():
    from tests.helpers import make_client
    client = make_client(auth=False, environment="production")
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_default_env_is_production_when_unset(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    import app.config as cfg
    monkeypatch.setattr(cfg, "load_dotenv", lambda *a, **k: None)
    s = cfg.Settings.from_env()
    assert s.environment == "production"
