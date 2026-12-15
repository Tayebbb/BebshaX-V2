"""Unit tests for the minimal health/readiness service (INF-04)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from bebshax.obs.health import create_app


def test_healthz_returns_ok(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = TestClient(create_app())
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "bebshax-backend"
    assert body["mode"] == "FAKE"


def test_readyz_returns_503_when_database_url_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = TestClient(create_app())
    resp = client.get("/readyz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["ok"] is False


class _StubWorker:
    def __init__(self, *, running: bool, crashed: bool = False) -> None:
        self.is_running = running
        self.has_crashed = crashed


def test_healthz_returns_503_when_worker_crashed(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)
    app = create_app()
    app.state.worker = _StubWorker(running=False, crashed=True)
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "unhealthy"
    assert body["worker"] == "crashed"


def test_healthz_returns_503_when_worker_stopped(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)
    app = create_app()
    app.state.worker = _StubWorker(running=False, crashed=False)
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "unhealthy"
    assert body["worker"] == "stopped"


def test_healthz_returns_200_when_worker_running(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    monkeypatch.delenv("BEBSHAX_DISABLE_WORKER", raising=False)
    app = create_app()
    app.state.worker = _StubWorker(running=True, crashed=False)
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["worker"] == "running"
