"""Durable PublishGate persisting labeled Briefs and Claims (FAKE fixtures, or LIVE with the simulation disclaimer)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.briefs import Brief, Claim
from bebshax.data.models.runs import Run

FAKE_DISCLAIMER = (
    "FAKE_FIXTURE: Synthetic fixture brief generated in FAKE mode for testing only. "
    "Do not treat as real market research."
)
FAKE_ATTRIBUTION = "FAKE mode fixture (BebshaX FakeLLM / FakeTools)"


class FakeInsufficientDataError(Exception):
    """Raised when no supported or partial findings exist to publish."""


class PostgresFakePublishGate:
    """Buffers a labeled FAKE Brief + Claims during graph execution and flushes atomically."""

    def __init__(
        self,
        *,
        workspace_id: str,
        study_id: str,
        run_id: str,
        insufficient_data_exc: type[Exception] = FakeInsufficientDataError,
        disclaimer: str = FAKE_DISCLAIMER,
        attribution: str = FAKE_ATTRIBUTION,
    ) -> None:
        self._disclaimer = disclaimer
        self._attribution = attribution
        self._workspace_id = workspace_id
        self._study_id = study_id
        self._run_id = run_id
        self._insufficient_data_exc = insufficient_data_exc
        self._published_result: dict[str, Any] | None = None
        self._pending_brief: dict[str, Any] | None = None
        self._pending_claims: list[dict[str, Any]] = []

    async def publish(self, run_id: str, draft: dict[str, Any], claims: list[dict[str, Any]]) -> dict[str, Any]:
        if self._published_result is not None:
            return self._published_result

        by_id = {c["id"]: c for c in claims}
        findings = [c for c in claims if c["support"] in ("SUPPORTED", "PARTIAL")]
        if not findings:
            raise self._insufficient_data_exc("no supported evidence or panel findings")

        withheld = [
            c for c in claims
            if c["support"] in ("UNSUPPORTED", "CONTRADICTED") and c["type"] != "ASSUMPTION"
        ]
        counts = {"EVIDENCE": 0, "SYNTHETIC": 0, "ASSUMPTION": 0}
        for c in claims:
            if c["support"] in ("SUPPORTED", "PARTIAL"):
                counts[c["type"]] += 1
            else:
                counts["ASSUMPTION"] += 1

        for section in draft["sections"]:
            unknown = [cid for cid in section["claim_ids"] if cid not in by_id]
            if unknown:
                raise ValueError(f"brief references unknown claims {unknown}")

        brief_id = f"brf_{run_id[4:]}"
        self._published_result = {
            "brief_id": brief_id,
            "claim_counts": counts,
            "withheld_claims": len(withheld),
        }
        self._pending_claims = list(claims)
        self._pending_brief = {
            "id": brief_id,
            "workspace_id": self._workspace_id,
            "run_id": run_id,
            "study_id": self._study_id,
            "sections": draft["sections"],
            "validation_plan": draft["validation_plan"],
            "claim_counts": counts,
            "withheld_claims_count": len(withheld),
            "disclaimer": self._disclaimer,
            "attribution": self._attribution[:1000],
            "published_at": datetime.now(timezone.utc),
        }
        return self._published_result

    async def flush(self, session: AsyncSession) -> None:
        """Persist buffered Claims and labeled FAKE Brief in the caller's transaction."""
        if self._pending_brief is None:
            return

        lock_stmt = (
            select(Run.__table__)
            .where(Run.workspace_id == self._workspace_id, Run.id == self._run_id)
            .with_for_update()
        )
        run_row = (await session.execute(lock_stmt)).mappings().one_or_none()
        if run_row is None or run_row["status"] == "CANCELLED" or bool(run_row.get("cancel_requested")):
            return

        for claim in self._pending_claims:
            text_val = str(claim.get("text") or "").strip()
            if len(text_val) < 5:
                text_val = f"{text_val} (fixture)".strip()
            stmt = (
                pg_insert(Claim.__table__)
                .values(
                    id=claim["id"],
                    workspace_id=self._workspace_id,
                    run_id=self._run_id,
                    type=claim["type"],
                    section=claim["section"],
                    hypothesis_id=claim.get("hypothesis_id"),
                    text=text_val[:600],
                    support=claim["support"],
                    robustness=claim.get("robustness"),
                    node=claim.get("node") or "synthesizer",
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            await session.execute(stmt)

        brief_stmt = (
            pg_insert(Brief.__table__)
            .values(**self._pending_brief)
            .on_conflict_do_nothing(index_elements=["run_id"])
        )
        await session.execute(brief_stmt)
