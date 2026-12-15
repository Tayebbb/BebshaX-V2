"""Public methodology, limitations and persona-pack attribution (CC-BY-4.0)."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.data.models.runs import PersonaPack

router = APIRouter(tags=["About"])

_TEXT = {
    "en": {
        "method": (
            "BebshaX stress-tests a business decision in four steps. A planner turns your question into "
            "hypotheses and survey questions, which you approve. An evidence analyst searches only the sources "
            "you uploaded and cites exact passages. A panel of synthetic personas, drawn from NVIDIA's "
            "census-grounded Nemotron-Personas dataset, answers each scenario; answers are re-asked with "
            "paraphrased and reordered questions to test robustness. A critic checks every claim against its "
            "citation before the brief is published, and unsupported claims are withheld or marked as assumptions."
        ),
        "limitations": [
            "Synthetic personas are simulations, not real customers. They do not measure real market demand.",
            "The Bangladesh panel uses Bengali-speaking personas from India as a proxy; local differences are not modelled.",
            "Evidence claims are only as good as the sources you upload.",
            "Language models can be wrong or biased even when a claim passes verification.",
            "Use the validation plan to test important claims with real customers before acting on them.",
        ],
    },
    "bn": {
        "method": (
            "BebshaX চার ধাপে একটি ব্যবসায়িক সিদ্ধান্ত যাচাই করে। পরিকল্পনাকারী আপনার প্রশ্ন থেকে অনুমান ও জরিপের "
            "প্রশ্ন তৈরি করে, যা আপনি অনুমোদন করেন। প্রমাণ বিশ্লেষক শুধু আপনার আপলোড করা উৎস খোঁজে এবং হুবহু অংশ উদ্ধৃত করে। "
            "NVIDIA-র আদমশুমারি-ভিত্তিক Nemotron-Personas ডেটাসেট থেকে নেওয়া কৃত্রিম চরিত্রের একটি প্যানেল প্রতিটি পরিস্থিতির "
            "উত্তর দেয়; প্রশ্ন অন্যভাবে লিখে ও ক্রম বদলে আবার জিজ্ঞেস করে ফলাফলের স্থিতি পরীক্ষা করা হয়। প্রকাশের আগে একজন "
            "সমালোচক প্রতিটি দাবি তার উৎসের সাথে মিলিয়ে দেখে; সমর্থনহীন দাবি বাদ পড়ে বা অনুমান হিসেবে চিহ্নিত হয়।"
        ),
        "limitations": [
            "কৃত্রিম চরিত্রগুলো সিমুলেশন, প্রকৃত ক্রেতা নয়। এগুলো বাজারের প্রকৃত চাহিদা মাপে না।",
            "বাংলাদেশের প্যানেলে ভারতের বাংলাভাষী চরিত্র প্রতিনিধি হিসেবে ব্যবহৃত হয়; স্থানীয় পার্থক্য এখানে ধরা হয়নি।",
            "প্রমাণভিত্তিক দাবির মান আপনার আপলোড করা উৎসের মানের ওপর নির্ভর করে।",
            "যাচাই পার হলেও ভাষা মডেল ভুল বা পক্ষপাতদুষ্ট হতে পারে।",
            "গুরুত্বপূর্ণ সিদ্ধান্তের আগে যাচাই পরিকল্পনা ধরে প্রকৃত ক্রেতাদের সাথে দাবিগুলো পরীক্ষা করুন।",
        ],
    },
}
_MANIFEST_KEYS = ("dataset", "dataset_url", "license", "attribution", "modification_notice", "region_label",
                  "proxy_for", "manifest_hash")


@router.get("/about")
async def about_route(
    session: Annotated[AsyncSession, Depends(get_db_session)], lang: Literal["en", "bn"] = "en",
) -> dict:
    """Public: how a Run works, its limitations, and the persona datasets with their licences."""
    rows = (await session.execute(select(PersonaPack.__table__).where(
        PersonaPack.manifest["mode"].astext == "LIVE").order_by(PersonaPack.slug))).mappings().all()
    packs = [{
        "id": r["id"], "version": str(r["version"]), "dataset_revision": r["dataset_revision"],
        "manifest": {k: r["manifest"].get(k) for k in _MANIFEST_KEYS}, "uri": r["uri"], "active": True,
        "created_at": r["created_at"].isoformat(),
    } for r in rows]
    return {"lang": lang, **_TEXT[lang], "persona_packs": packs}
