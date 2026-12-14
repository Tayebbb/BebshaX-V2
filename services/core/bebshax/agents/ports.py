"""Interfaces the agent graph needs from modules owned by others, plus in-memory stand-ins.

Real implementations:
  RunStore.transition / cancel_requested   -> domain/runs state machine (Pantha, BE-04)
  RunStore.emit                            -> run_event writer with seq assignment (Pantha, BE-05)
  RunStore.get_step / put_step             -> run_step table (data/, Pantha) — idempotency anchor (04 §5)
  DataStore                                -> panel_response, panel_stat, claim tables (data/, Pantha)
  PublishGate                              -> domain/brief PublishGate (Pantha, BE-07)

MemoryStore and FakePublishGate implement them for FAKE runs and tests only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol


class RunStore(Protocol):
    async def get_step(self, run_id: str, step_key: str) -> dict | None: ...
    async def put_step(self, run_id: str, step_key: str, output: dict, *, node: str | None = None,
                       completion: dict | None = None) -> None: ...
    async def status(self, run_id: str) -> str | None: ...
    async def transition(self, run_id: str, to: str, reason: str | None = None) -> bool: ...
    async def cancel_requested(self, run_id: str) -> bool: ...
    async def emit(self, run_id: str, type_: str, node: str | None, payload: dict,
                   dedupe_key: str | None = None) -> None: ...


class DataStore(Protocol):
    async def save_response(self, run_id: str, rec: dict) -> None: ...
    async def responses(self, run_id: str, variant: str | None = None) -> list[dict]: ...
    async def save_stats(self, run_id: str, stats: list[dict]) -> None: ...
    async def stats(self, run_id: str) -> list[dict]: ...
    async def save_claims(self, run_id: str, claims: list[dict]) -> list[dict]: ...
    async def claims(self, run_id: str) -> list[dict]: ...


class InsufficientData(Exception):
    """BR-6: no valid panel responses AND no evidence -> FAILED_INSUFFICIENT_DATA."""


class PublishGate(Protocol):
    async def publish(self, run_id: str, draft: dict, claims: list[dict]) -> dict:
        """Returns {brief_id, claim_counts{EVIDENCE,SYNTHETIC,ASSUMPTION}, withheld_claims}."""
        ...


TERMINAL = {"PUBLISHED", "CANCELLED", "BUDGET_EXCEEDED", "FAILED_POLICY", "FAILED_VALIDATION", "FAILED_LLM_OUTPUT",
            "FAILED_PROVIDER", "FAILED_INSUFFICIENT_DATA", "FAILED_INTERNAL"}


@dataclass
class MemoryStore:
    """In-memory RunStore + DataStore. Events follow contracts/events.schema.json."""
    modes: dict[str, str] = field(default_factory=dict)
    events: dict[str, list[dict]] = field(default_factory=dict)
    _status: dict[str, str | None] = field(default_factory=dict)
    _cancel: set[str] = field(default_factory=set)
    _steps: dict[tuple[str, str], dict] = field(default_factory=dict)
    _dedupe: set[tuple[str, str]] = field(default_factory=set)
    _responses: dict[str, dict[tuple, dict]] = field(default_factory=dict)
    _stats: dict[str, list[dict]] = field(default_factory=dict)
    _claims: dict[str, list[dict]] = field(default_factory=dict)

    def register_run(self, run_id: str, mode: str) -> None:
        self.modes[run_id] = mode
        self._status.setdefault(run_id, None)
        self.events.setdefault(run_id, [])

    def request_cancel(self, run_id: str) -> None:
        self._cancel.add(run_id)

    # ---- RunStore ----
    async def get_step(self, run_id, step_key):
        return self._steps.get((run_id, step_key))

    async def put_step(self, run_id, step_key, output, *, node=None, completion=None):
        self._steps.setdefault((run_id, step_key), output)  # first write wins, like ON CONFLICT DO NOTHING
        if completion is not None:
            await self.emit(run_id, "node.completed", node, completion, f"{step_key}:completed")

    async def status(self, run_id):
        return self._status.get(run_id)

    async def transition(self, run_id, to, reason=None):
        cur = self._status.get(run_id)
        if cur == to or cur in TERMINAL:
            return False
        self._status[run_id] = to
        payload = {"from": cur, "to": to}
        if reason:
            payload["reason"] = reason
        await self.emit(run_id, "run.status_changed", None, payload)
        return True

    async def cancel_requested(self, run_id):
        return run_id in self._cancel

    async def emit(self, run_id, type_, node, payload, dedupe_key=None):
        if dedupe_key:
            if (run_id, dedupe_key) in self._dedupe:
                return
            self._dedupe.add((run_id, dedupe_key))
        evs = self.events.setdefault(run_id, [])
        seq = len(evs) + 1
        evs.append({"schema_version": 1, "id": f"{run_id}:{seq}", "run_id": run_id, "seq": seq,
                    "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "mode": self.modes.get(run_id, "FAKE"), "type": type_, "node": node, "payload": payload})

    # ---- DataStore ----
    async def save_response(self, run_id, rec):
        key = (rec["persona_id"], rec["scenario_id"], rec["variant"])
        self._responses.setdefault(run_id, {}).setdefault(key, rec)

    async def responses(self, run_id, variant=None):
        return [r for r in self._responses.get(run_id, {}).values() if variant is None or r["variant"] == variant]

    async def save_stats(self, run_id, stats):
        have = {s["stat_id"] for s in self._stats.get(run_id, [])}
        self._stats.setdefault(run_id, []).extend(s for s in stats if s["stat_id"] not in have)

    async def stats(self, run_id):
        return list(self._stats.get(run_id, []))

    async def save_claims(self, run_id, claims):
        existing = self._claims.setdefault(run_id, [])
        by_ref = {c["ref"]: c for c in existing}
        for c in claims:
            if c["ref"] not in by_ref:
                c = {**c, "id": f"clm_{run_id[4:]}{len(existing) + 1:03d}"}
                existing.append(c)
                by_ref[c["ref"]] = c
        return [by_ref[c["ref"]] for c in claims]

    async def claims(self, run_id):
        return list(self._claims.get(run_id, []))


@dataclass
class FakePublishGate:
    """Minimal stand-in for Pantha's PublishGate (BE-07): BR-3 (UNSUPPORTED/CONTRADICTED claims never
    appear as findings) and BR-6 (no data -> no brief). The real gate also enforces BR-2/4 and renders."""
    published: dict[str, dict] = field(default_factory=dict)

    async def publish(self, run_id, draft, claims):
        if run_id in self.published:
            return self.published[run_id]
        by_id = {c["id"]: c for c in claims}
        findings = [c for c in claims if c["support"] in ("SUPPORTED", "PARTIAL")]
        if not findings:
            raise InsufficientData("no supported evidence or panel findings")
        withheld = [c for c in claims if c["support"] in ("UNSUPPORTED", "CONTRADICTED") and c["type"] != "ASSUMPTION"]
        counts = {"EVIDENCE": 0, "SYNTHETIC": 0, "ASSUMPTION": 0}
        for c in claims:
            if c["support"] in ("SUPPORTED", "PARTIAL"):
                counts[c["type"]] += 1
            else:
                counts["ASSUMPTION"] += 1  # BR-3: moved to Assumptions / gaps
        for s in draft["sections"]:
            unknown = [i for i in s["claim_ids"] if i not in by_id]
            if unknown:
                raise ValueError(f"brief references unknown claims {unknown}")
        out = {"brief_id": f"brf_{run_id[4:]}", "claim_counts": counts, "withheld_claims": len(withheld)}
        self.published[run_id] = out
        return out
