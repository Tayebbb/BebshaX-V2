"""In-process async worker loop for the Postgres job queue."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Awaitable, Callable, Mapping

from bebshax.domain.runs.store import LeaseLostError
from bebshax.jobs.handlers import JobHandler
from bebshax.jobs.queue import (
    DEFAULT_BASE_BACKOFF_S,
    DEFAULT_MAX_BACKOFF_S,
    DEFAULT_STALE_AFTER_S,
    Job,
    JobQueue,
)

logger = logging.getLogger(__name__)

DEFAULT_LOCK_REFRESH_INTERVAL_S = 20.0


class NonRetryableJobError(Exception):
    """Raised when a job should transition directly to failed without retries."""


class JobCancelledError(Exception):
    """Raised when a running job observes a cancellation request between steps."""


def _handler_accepts_cancel_check(handler: JobHandler) -> bool:
    try:
        sig = inspect.signature(handler)
    except (TypeError, ValueError):
        return False
    params = list(sig.parameters.values())
    if "is_cancelled" in sig.parameters:
        return True
    positional = [
        p for p in params if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    return len(positional) >= 2 or any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)


class JobWorker:
    """Polls JobQueue, runs handlers, refreshes locks, and handles clean shutdown."""

    def __init__(
        self,
        queue: JobQueue,
        handlers: Mapping[str, JobHandler],
        *,
        kinds: tuple[str, ...] | None = None,
        poll_interval_s: float = 0.5,
        lock_refresh_interval_s: float = DEFAULT_LOCK_REFRESH_INTERVAL_S,
        stale_recovery_interval_s: float = DEFAULT_LOCK_REFRESH_INTERVAL_S,
        stale_after_s: float = DEFAULT_STALE_AFTER_S,
        base_backoff_s: float = DEFAULT_BASE_BACKOFF_S,
        max_backoff_s: float = DEFAULT_MAX_BACKOFF_S,
        on_job_terminal: Callable[[Job, str, str | None], Awaitable[Any]] | None = None,
        reconcile: Callable[[], Awaitable[Any]] | None = None,
    ) -> None:
        self.queue = queue
        self.handlers = dict(handlers)
        self.kinds = kinds
        self.poll_interval_s = poll_interval_s
        self.lock_refresh_interval_s = lock_refresh_interval_s
        self.stale_recovery_interval_s = stale_recovery_interval_s
        self.stale_after_s = stale_after_s
        self.base_backoff_s = base_backoff_s
        self.max_backoff_s = max_backoff_s
        self._on_job_terminal = on_job_terminal
        self._reconcile = reconcile

        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._last_recovery_ts: float = 0.0

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def has_crashed(self) -> bool:
        return (
            self._task is not None
            and self._task.done()
            and not self._task.cancelled()
            and self._task.exception() is not None
        )

    def start(self) -> asyncio.Task[None]:
        if self.is_running:
            assert self._task is not None
            return self._task
        self._stop_event.clear()
        self._task = asyncio.create_task(self.run_forever(), name="bebshax-job-worker")
        return self._task

    async def stop(self, timeout: float = 10.0) -> None:
        self._stop_event.set()
        if self._task is None:
            return
        try:
            await asyncio.wait_for(self._task, timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("Job worker did not finish within %.1fs; cancelling task", timeout)
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None

    async def _refresh_lock_loop(self, job: Job, done: asyncio.Event) -> None:
        while not done.is_set():
            try:
                await asyncio.wait_for(done.wait(), timeout=self.lock_refresh_interval_s)
                return
            except asyncio.TimeoutError:
                try:
                    still_owned = await self.queue.refresh_lock(job.id, attempt=job.attempts)
                    if not still_owned:
                        return
                except Exception:
                    logger.exception("Failed to refresh lock for job %s", job.id)

    async def run_once(self) -> bool:
        """Claim and execute at most one job. Returns True if a job was processed."""
        job = await self.queue.claim(kinds=self.kinds)
        if job is None:
            return False

        handler = self.handlers.get(job.kind)
        if handler is None:
            logger.error("No handler registered for job %s (kind=%s)", job.id, job.kind)
            await self.queue.fail(
                job.id,
                f"Unknown job kind: {job.kind}",
                attempt=job.attempts,
                retryable=False,
            )
            return True

        async def is_cancelled() -> bool:
            return await self.queue.is_cancel_requested(job.id)

        if job.cancel_requested or await is_cancelled():
            if await self.queue.mark_cancelled(job.id, attempt=job.attempts) and self._on_job_terminal is not None:
                await self._on_job_terminal(job, "cancelled", None)
            logger.info("Job %s (kind=%s) cancelled before start", job.id, job.kind)
            return True

        done = asyncio.Event()
        heartbeat_task = asyncio.create_task(
            self._refresh_lock_loop(job, done),
            name=f"bebshax-job-lock-{job.id}",
        )
        try:
            if _handler_accepts_cancel_check(handler):
                result = await handler(job, is_cancelled)  # type: ignore[call-arg]
            else:
                result = await handler(job)
        except asyncio.CancelledError:
            raise
        except JobCancelledError:
            if await self.queue.mark_cancelled(job.id, attempt=job.attempts) and self._on_job_terminal is not None:
                await self._on_job_terminal(job, "cancelled", None)
            logger.info("Job %s (kind=%s) cancelled cleanly", job.id, job.kind)
        except LeaseLostError:
            logger.warning(
                "Job %s (kind=%s, attempt=%d) lost lease; aborting without fail/complete",
                job.id,
                job.kind,
                job.attempts,
            )
        except NonRetryableJobError as exc:
            logger.warning("Job %s failed permanently: %s", job.id, exc)
            new_status = await self.queue.fail(job.id, exc, attempt=job.attempts, retryable=False)
            if new_status == "failed" and self._on_job_terminal is not None:
                await self._on_job_terminal(job, "failed", str(exc))
        except Exception as exc:
            logger.exception(
                "Job %s (kind=%s, attempt=%d/%d) failed",
                job.id,
                job.kind,
                job.attempts,
                job.max_attempts,
            )
            new_status = await self.queue.fail(
                job.id,
                exc,
                attempt=job.attempts,
                retryable=True,
                base_backoff_s=self.base_backoff_s,
                max_backoff_s=self.max_backoff_s,
            )
            if new_status == "failed" and self._on_job_terminal is not None:
                await self._on_job_terminal(job, "failed", str(exc))
        else:
            if await is_cancelled():
                if await self.queue.mark_cancelled(job.id, attempt=job.attempts) and self._on_job_terminal is not None:
                    await self._on_job_terminal(job, "cancelled", None)
                logger.info("Job %s (kind=%s) cancelled before completion", job.id, job.kind)
            else:
                completed = await self.queue.complete(job.id, result=result, attempt=job.attempts)
                if completed:
                    logger.info("Job %s (kind=%s) succeeded", job.id, job.kind)
                elif await is_cancelled():
                    if (
                        await self.queue.mark_cancelled(job.id, attempt=job.attempts)
                        and self._on_job_terminal is not None
                    ):
                        await self._on_job_terminal(job, "cancelled", None)
                    logger.info("Job %s (kind=%s) cancelled during completion", job.id, job.kind)
        finally:
            done.set()
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass
        return True

    async def _maybe_recover_stale(self) -> None:
        now = time.monotonic()
        if self._last_recovery_ts and (now - self._last_recovery_ts) < self.stale_recovery_interval_s:
            return
        self._last_recovery_ts = now
        requeued, failed = await self.queue.recover_stale_jobs(
            stale_after_s=self.stale_after_s,
            base_backoff_s=self.base_backoff_s,
            max_backoff_s=self.max_backoff_s,
        )
        if requeued or failed:
            logger.warning(
                "Recovered stale running jobs: requeued=%d failed=%d",
                requeued,
                failed,
            )
        if self._reconcile is not None:
            await self._reconcile()

    async def run_forever(self, stop_event: asyncio.Event | None = None) -> None:
        event = stop_event or self._stop_event
        logger.info("BebshaX job worker started")
        try:
            while not event.is_set():
                try:
                    await self._maybe_recover_stale()
                    processed = await self.run_once()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Job worker loop error; backing off %.1fs", self.poll_interval_s)
                    processed = False

                if not processed:
                    try:
                        await asyncio.wait_for(event.wait(), timeout=self.poll_interval_s)
                    except asyncio.TimeoutError:
                        pass
        finally:
            logger.info("BebshaX job worker stopped")
