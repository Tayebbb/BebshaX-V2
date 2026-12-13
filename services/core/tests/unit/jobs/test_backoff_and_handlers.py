"""Unit tests for job backoff math and ResearchRunner FAKE-mode job handler."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

import pytest

from bebshax.jobs.handlers import DEFAULT_JOB_KIND, run_research_job
from bebshax.jobs.queue import Job, compute_backoff_s

ALLOWED_CLAIM_LABELS = {"EVIDENCE", "SYNTHETIC", "ASSUMPTION", "REPLAY"}


def _make_job(payload: dict) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        id=uuid.uuid4(),
        kind=DEFAULT_JOB_KIND,
        payload=payload,
        status="running",
        attempts=1,
        max_attempts=3,
        last_error=None,
        result=None,
        run_after=now,
        created_at=now,
        updated_at=now,
        locked_at=now,
    )


def test_compute_backoff_exponential_and_capped():
    assert compute_backoff_s(1, base_backoff_s=2.0, max_backoff_s=10.0) == 2.0
    assert compute_backoff_s(2, base_backoff_s=2.0, max_backoff_s=10.0) == 4.0
    assert compute_backoff_s(3, base_backoff_s=2.0, max_backoff_s=10.0) == 8.0
    assert compute_backoff_s(4, base_backoff_s=2.0, max_backoff_s=10.0) == 10.0


def test_run_research_job_fake_mode_publishes_with_intact_labels(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    job = _make_job({"lang": "en", "seed": 42})

    result = asyncio.run(run_research_job(job))

    assert result["mode"] == "FAKE"
    assert result["status"] == "PUBLISHED"
    assert result["degraded"] is False
    assert result["calls"] > 0
    assert result["brief"] is not None
    assert len(result["brief"]["sections"]) > 0
    assert len(result["claims"]) > 0
    for claim in result["claims"]:
        assert claim["type"] in ALLOWED_CLAIM_LABELS


def test_run_research_job_rejects_non_fake_mode():
    job = _make_job({"mode": "LIVE"})
    with pytest.raises(ValueError, match="FAKE"):
        asyncio.run(run_research_job(job))
