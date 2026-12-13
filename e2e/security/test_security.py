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
METHODS = ("get", "post", "put", "patch", "delete")


def _operations():
    import yaml

    spec = yaml.safe_load(OPENAPI.read_text("utf-8"))
    default_security = spec.get("security") or []
    for path, item in spec["paths"].items():
        for method in METHODS:
            if method in item:
                yield path, method, item[method], default_security


@pytest.mark.skipif(not OPENAPI.exists(), reason="needs contracts/openapi.yaml (C-01)")
def test_contract_every_v1_operation_requires_auth():
    """07 §6 broken auth: every /v1 operation needs the bearer token unless it is the public About page."""
    public_ok = {("/v1/about", "get")}
    open_ops = [
        f"{m.upper()} {p}"
        for p, m, op, default in _operations()
        if p.startswith("/v1/") and (p, m) not in public_ok and not op.get("security", default)
    ]
    assert not open_ops, f"unauthenticated /v1 operations: {open_ops}"


@pytest.mark.skipif(not OPENAPI.exists(), reason="needs contracts/openapi.yaml (C-01)")
def test_contract_every_id_scoped_operation_documents_404():
    """07 §6 IDOR control: a foreign-workspace id answers 404, never 403 or the object. Every operation
    addressed by a resource id must document that 404, so clients and the live matrix can rely on it."""
    missing = [
        f"{m.upper()} {p}"
        for p, m, op, _ in _operations()
        if p.startswith("/v1/") and "{" in p and "404" not in {str(k) for k in op.get("responses", {})}
    ]
    assert not missing, f"id-scoped operations without a 404 response: {missing}"


@pytest.mark.skip(
    reason="live IDOR matrix (every id-scoped operation x foreign workspace, incl. /mcp) runs against "
    "the deployed runs/studies API with two test users (BE-02/BE-04, AI-13); "
    "the operation list comes from _operations()"
)
def test_idor_matrix_live(): ...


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
