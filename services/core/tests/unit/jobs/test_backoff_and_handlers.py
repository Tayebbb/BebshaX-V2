"""Unit tests for job backoff math and ResearchRunner FAKE-mode job handler."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

import pytest

from bebshax.jobs.handlers import DEFAULT_JOB_KIND, run_research_job
from bebshax.jobs.queue import DEFAULT_STALE_AFTER_S, Job, compute_backoff_s
from bebshax.jobs.worker import DEFAULT_LOCK_REFRESH_INTERVAL_S, JobCancelledError, JobWorker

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


def test_default_lock_lease_and_heartbeat_constants():
    assert DEFAULT_STALE_AFTER_S == 60.0
    assert DEFAULT_LOCK_REFRESH_INTERVAL_S == 20.0
    worker = JobWorker(queue=None, handlers={})  # type: ignore[arg-type]
    assert worker.stale_after_s == 60.0
    assert worker.lock_refresh_interval_s == 20.0


def test_run_research_job_respects_cancel_check_between_steps(monkeypatch):
    monkeypatch.setenv("BEBSHAX_MODE", "FAKE")
    job = _make_job({"lang": "en", "seed": 42})
    calls = 0

    async def cancel_after_start() -> bool:
        nonlocal calls
        calls += 1
        # False before runner.start(), True immediately after runner.start() before approve()
        return calls >= 2

    with pytest.raises(JobCancelledError):
        asyncio.run(run_research_job(job, is_cancelled=cancel_after_start))
    assert calls == 2
