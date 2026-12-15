"""Sample Studies seeded into a brand-new personal Workspace.

Judges and first-time users land on ready-to-run decisions instead of an empty list. The Studies are
ordinary drafts: nothing is simulated until the user starts a Run, so every result they see is real.
"""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.studies import Scenario, Study
from bebshax.data.repository import WorkspaceRepository

SAMPLE_STUDIES: list[dict[str, Any]] = [
    {
        "title": "Sample: Micro-savings feature for Dhaka gig workers",
        "decision_question": "Should we launch a daily auto-save feature for ride-share and delivery workers "
        "in Dhaka, and how should we price it?",
        "context": "Mobile-wallet app with 400k monthly users in Bangladesh. Most users are paid daily in cash or "
        "via mobile money. Competitors offer savings only with monthly minimums.",
        "lang": "en",
        "persona_pack": "bn_in_proxy",
        "market": {"age_min": 20, "age_max": 45},
        "scenarios": [
            {"label": "Free, 1% bonus", "description": "Auto-save 20 taka per day, free, with a 1% yearly bonus."},
            {"label": "BDT 30 per month", "description": "Same feature for a 30 taka monthly fee, 3% yearly bonus."},
            {"label": "Employer match", "description": "Free, and partner fleets match 10% of what drivers save."},
        ],
    },
    {
        "title": "Sample: Pricing a budgeting app for US students",
        "decision_question": "Which pricing model would get the most US college students to pay for our "
        "budgeting app after a free trial?",
        "context": "Budgeting app that links bank accounts and splits shared bills. 30-day free trial today.",
        "lang": "en",
        "persona_pack": "usa",
        "market": {"age_min": 18, "age_max": 26},
        "scenarios": [
            {"label": "$4.99 per month", "description": "Monthly subscription, cancel anytime."},
            {"label": "$29 per year", "description": "Annual plan only, paid upfront after the trial."},
            {"label": "Freemium", "description": "Free core budgeting; $2.99 per month for bill splitting."},
        ],
    },
    {
        "title": "Sample: Should we back a BNPL startup?",
        "decision_question": "Would US shoppers aged 25 to 45 trust and use a new buy-now-pay-later option "
        "for groceries enough to justify an angel investment?",
        "context": "Pre-seed startup offering pay-in-4 for grocery orders above $50, no late fees, soft credit check.",
        "lang": "en",
        "persona_pack": "usa",
        "market": {"age_min": 25, "age_max": 45},
        "scenarios": [
            {"label": "Pay in 4, no fees", "description": "Four interest-free payments, no late fees."},
            {"label": "Pay in 30 days", "description": "Pay the full amount 30 days later, $1 fee."},
        ],
    },
]


def sample_studies_enabled() -> bool:
    """Seeding is opt-in per environment: BEBSHAX_SAMPLE_STUDIES=1."""
    return os.environ.get("BEBSHAX_SAMPLE_STUDIES", "").strip().lower() in {"1", "true", "yes"}


async def seed_sample_studies(session: AsyncSession, workspace_id: str) -> None:
    """Insert the sample Studies into a freshly created personal Workspace (caller owns the transaction)."""
    repo = WorkspaceRepository(session, workspace_id)
    for sample in SAMPLE_STUDIES:
        study = await repo.add(
            Study,
            title=sample["title"],
            decision_question=sample["decision_question"],
            context=sample["context"],
            market=sample["market"],
            lang=sample["lang"],
            persona_pack=sample["persona_pack"],
        )
        for position, scenario in enumerate(sample["scenarios"], start=1):
            await repo.add(Scenario, study_id=study["id"], position=position, **scenario)
