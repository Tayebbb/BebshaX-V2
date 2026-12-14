"""Durable FAKE graph data for resuming across worker processes."""

from __future__ import annotations

import asyncio
from typing import Any

from bebshax.agents.ports import MemoryStore
from bebshax.domain.runs.progress import DurableRunStore


class FakeRunArtifacts(MemoryStore):
    """Use fixture IDs and selection semantics while keeping graph data across retries."""

    def __init__(self, run_id: str, store: DurableRunStore, data: dict[str, Any]) -> None:
        super().__init__()
        self._store = store
        self._artifact_lock = asyncio.Lock()
        self._responses[run_id] = {
            (r["persona_id"], r["scenario_id"], r["variant"]): r for r in data.get("responses", [])
        }
        self._stats[run_id] = data.get("stats", [])
        self._claims[run_id] = data.get("claims", [])

    async def _save(self, run_id: str) -> None:
        await self._store.save_artifacts(
            {
                "responses": await self.responses(run_id),
                "stats": await self.stats(run_id),
                "claims": await self.claims(run_id),
            }
        )

    async def save_response(self, run_id, rec):
        async with self._artifact_lock:
            await super().save_response(run_id, rec)
            await self._save(run_id)

    async def save_stats(self, run_id, stats):
        async with self._artifact_lock:
            await super().save_stats(run_id, stats)
            await self._save(run_id)

    async def save_claims(self, run_id, claims):
        async with self._artifact_lock:
            saved = await super().save_claims(run_id, claims)
            await self._save(run_id)
            return saved
