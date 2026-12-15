"""Persona Pack fixture resolution and mode availability checks."""
from __future__ import annotations

import os
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import PersonaPack

FAKE_ENVS = frozenset({"test", "testing", "staging", "dev", "development", "local"})


def is_fake_mode_allowed() -> bool:
    """Allow explicit FAKE mode in test, dev, and staging environments."""
    env = os.environ.get("BEBSHAX_ENV", "test").strip().lower()
    return env in FAKE_ENVS


def is_live_mode_configured() -> bool:
    """LIVE needs a Gemini key and reasoning and fast routes (BEBSHAX_GEMINI_{REASONING,FAST}_MODEL)."""
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        return False
    return all(os.environ.get(f"BEBSHAX_GEMINI_{tier}_MODEL", "").strip() for tier in ("REASONING", "FAST"))


def is_mode_available(mode: str) -> bool:
    """Check whether the requested execution mode is available in this runtime."""
    if mode == "LIVE":
        return is_live_mode_configured()
    return mode == "FAKE" and is_fake_mode_allowed()


async def resolve_persona_pack(
    session: AsyncSession,
    *,
    slug: str,
    mode: str,
) -> dict[str, Any] | None:
    """Resolve the PersonaPack row for `slug` and execution `mode`.

    LIVE uses the newest pack built from the real dataset (manifest mode LIVE); FAKE uses the active fixture.
    """
    if mode == "LIVE":
        live = (
            select(PersonaPack.__table__)
            .where(PersonaPack.slug == slug, PersonaPack.manifest["mode"].astext == "LIVE")
            .order_by(PersonaPack.version.desc())
            .limit(1)
        )
        row = (await session.execute(live)).mappings().one_or_none()
        return dict(row) if row is not None else None
    stmt = select(PersonaPack.__table__).where(
        PersonaPack.slug == slug,
        PersonaPack.active.is_(True),
    )
    res = await session.execute(stmt)
    row = res.mappings().one_or_none()
    if row is None:
        return None
    pack = dict(row)
    if mode == "FAKE":
        manifest = pack.get("manifest") or {}
        is_fake_fixture = (
            manifest.get("mode") == "FAKE"
            or manifest.get("fixture") is True
            or str(pack.get("dataset_revision", "")).startswith("fake")
        )
        if not is_fake_fixture:
            return None
    return pack
