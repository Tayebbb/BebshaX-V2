"""EV-07 security suite (07 §6, 08 §6). Covers the HTTP surface that exists today (obs/health:
/healthz, /readyz) and scaffolds the matrix for the API that is coming (BE-02..BE-06, AI-13).

Runs in-process with FastAPI's TestClient, no database. Dependency audit (pip-audit) and secret
scanning (gitleaks) run as CI jobs, not here.
"""

from __future__ import annotations

import importlib
import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
SECRET_DSN = "postgresql://bebshax:S3cr3t-PW-xyz@db.invalid:5432/bebshax"


def client(monkeypatch, **env):
    monkeypatch.setenv("BEBSHAX_DISABLE_WORKER", "1")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    from bebshax.obs import health

    importlib.reload(health)
    return TestClient(health.create_app())


def test_readyz_never_leaks_connection_string(monkeypatch):
    c = client(monkeypatch, DATABASE_URL=SECRET_DSN)  # no lifespan: /readyz itself must fail closed
    r = c.get("/readyz")
    assert r.status_code == 503
    assert "S3cr3t" not in r.text and "db.invalid" not in r.text


def test_healthz_never_leaks_env(monkeypatch):
    with client(monkeypatch, GEMINI_API_KEY="AIzaFAKEKEY123") as c:
        r = c.get("/healthz")
    assert "AIzaFAKEKEY123" not in r.text


def test_cors_does_not_reflect_foreign_origins(monkeypatch):
    with client(monkeypatch, CORS_ORIGINS="https://app.example") as c:
        evil = c.get("/healthz", headers={"Origin": "https://evil.example"})
        good = c.get("/healthz", headers={"Origin": "https://app.example"})
    assert evil.headers.get("access-control-allow-origin") not in ("*", "https://evil.example")
    assert good.headers.get("access-control-allow-origin") == "https://app.example"


@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_health_endpoints_are_read_only(monkeypatch, method):
    with client(monkeypatch) as c:
        for path in ("/healthz", "/readyz"):
            assert getattr(c, method)(path).status_code == 405


def test_api_docs_disabled_in_production(monkeypatch):
    with client(monkeypatch, BEBSHAX_ENV="production") as c:
        assert c.get("/docs").status_code == 404


def test_no_env_or_key_files_tracked():
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    bad = [f for f in tracked if Path(f).name in (".env", ".env.local") or f.endswith((".pem", ".key"))]
    assert not bad, bad


# ---- scaffolds for the coming API (fail-closed: they start running the day their dependency lands) ----

OPENAPI = REPO / "contracts" / "openapi.yaml"


@pytest.mark.skipif(
    not OPENAPI.exists(),
    reason="IDOR matrix (every endpoint x foreign workspace, incl. /mcp) "
    "needs contracts/openapi.yaml (C-01) and auth (BE-02)",
)
def test_idor_matrix_covers_every_workspace_scoped_path():
    import yaml  # noqa: F401  (pyyaml arrives with C-01 tooling)

    pytest.fail("C-01 has landed: implement the IDOR matrix in e2e/api against staging (see e2e/README.md)")


SSRF_CASES = json.loads((Path(__file__).parent / "ssrf_cases.json").read_text("utf-8"))


def _fetcher():
    try:
        mod = importlib.import_module("bebshax.evidence.fetch")
    except ImportError:
        return None
    return getattr(mod, "check_url", None)


@pytest.mark.skipif(
    _fetcher() is None,
    reason="SSRF suite (E16) needs the SSRF-safe fetcher bebshax.evidence.fetch.check_url (BE-06, Pantha)",
)
@pytest.mark.parametrize("url", SSRF_CASES["blocked"])
def test_ssrf_blocked(url):
    check_url = _fetcher()
    with pytest.raises(Exception):  # noqa: B017 - the fetcher's own error type is BE-06's choice
        check_url(url)
