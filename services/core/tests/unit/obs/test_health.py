"""Unit tests for the minimal health/readiness service (INF-04)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from bebshax.obs.health import create_app


def test_healthz_returns_ok(monkeypatch):
    monkeypatch.setenv("BEBSHAX_ENV", "test")
    monkeypatch.setenv("BEBSHAX_LLM_MODE", "FAKE")
    client = TestClient(create_app())
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "bebshax-api"
    assert body["env"] == "test"
    assert body["mode"] == "FAKE"


def test_readyz_returns_503_when_database_url_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PGHOST", raising=False)
    client = TestClient(create_app())
    resp = client.get("/readyz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["ok"] is False
