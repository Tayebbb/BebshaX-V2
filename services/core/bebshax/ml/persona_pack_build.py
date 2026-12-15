"""Build the LIVE persona packs from NVIDIA Nemotron-Personas (CC-BY-4.0), pinned by revision (ML-01, ML-06).

Usage (downloads one pinned shard per pack from Hugging Face, then writes
bebshax/data/persona_packs/<slug>.jsonl.gz and <slug>.manifest.json):

    python -m bebshax.ml.persona_pack_build --download-dir /tmp/nemotron

Rebuilds are hash-identical: rows are filtered, sorted by uuid, sampled with seed 42, and every card
field is labelled SYNTHETIC (Nemotron personas are synthetic, census-grounded, not real people). No
income or personality fields are kept (BR-8).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import urllib.request
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "persona_packs"
PACK_SIZE = 3000
SEED = 42

PACKS = {
    "bn_in_proxy": {
        "dataset": "nvidia/Nemotron-Personas-India",
        "revision": "adefeefcc0fc3f85726d20bed0e4ed8d66372a54",
        "shard": "data/en_IN-00000-of-00011.parquet",
        "region_label": "Bengali-speaking India (proxy for Bangladesh)",
        "proxy_for": "Bangladesh",
    },
    "usa": {
        "dataset": "nvidia/Nemotron-Personas-USA",
        "revision": "5b4cd35ab46490c1da1bd2b5a2324d6f871be180",
        "shard": "data/train-00000-of-00011.parquet",
        "region_label": "United States",
        "proxy_for": None,
    },
}
LICENSE = "CC-BY-4.0"
MODIFICATION_NOTICE = (
    "Filtered, sampled (seed 42) and shortened by BebshaX; income and personality fields removed. "
    "Personas are synthetic and do not describe real people."
)


def _clip(text: str | None, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def _list(raw: str | None, limit: int = 6) -> list[str]:
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        try:
            items = json.loads(raw.replace("'", '"'))
        except ValueError:
            return []
    return [_clip(i, 60) for i in items if isinstance(i, str) and i.strip()][:limit]


def _pretty(value: str | None) -> str:
    value = str(value or "").strip()
    if value in {"", "-"}:
        return ""
    return value.replace("_", " ").strip().capitalize() if "_" in value or value.islower() else value


def _card(slug: str, row: dict) -> dict:
    spec = PACKS[slug]
    fields: dict[str, object] = {"age": int(row["age"]), "sex": _pretty(row.get("sex"))}
    if slug == "usa":
        region = ", ".join(x for x in (row.get("city"), row.get("state")) if x)
        fields.update(occupation=_pretty(row.get("occupation")), education=_pretty(row.get("education_level")),
                      marital_status=_pretty(row.get("marital_status")), region=region, first_language="English")
    else:
        region = ", ".join(x for x in (row.get("district"), row.get("state")) if x)
        fields.update(occupation=_pretty(row.get("occupation")), education=_pretty(row.get("education_level")),
                      marital_status=_pretty(row.get("marital_status")), region=region,
                      area=_pretty(row.get("zone")), first_language=_pretty(row.get("first_language")),
                      second_language=_pretty(row.get("second_language")))
    fields.update(
        background=_clip(row.get("cultural_background"), 420),
        interests=_list(row.get("hobbies_and_interests_list")),
        skills=_list(row.get("skills_and_expertise_list")),
        goals=_clip(row.get("career_goals_and_ambitions"), 260),
    )
    return {
        "persona_id": "per_" + re.sub(r"[^0-9A-Za-z]", "", row["uuid"]),
        "pack_id": f"{slug}@2",
        "region_label": spec["region_label"],
        "fields": {k: {"value": v, "provenance": "SYNTHETIC"} for k, v in fields.items() if v not in ("", [], None)},
    }


def _rows(slug: str, path: Path) -> list[dict]:
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    table = pq.read_table(path)
    if slug == "bn_in_proxy":
        mask = pc.or_(pc.equal(table["first_language"], "Bengali"), pc.equal(table["state"], "West Bengal"))
        table = table.filter(mask)
    table = table.filter(pc.greater_equal(table["age"], 18))
    rows = sorted(table.to_pylist(), key=lambda r: r["uuid"])
    return random.Random(SEED).sample(rows, min(PACK_SIZE, len(rows)))


def build(slug: str, shard: Path) -> dict:
    spec = PACKS[slug]
    cards = sorted((_card(slug, r) for r in _rows(slug, shard)), key=lambda c: c["persona_id"])
    payload = "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in cards).encode("utf-8")
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(OUT_DIR / f"{slug}.jsonl.gz", "wb", mtime=0) as fh:
        fh.write(payload)
    manifest = {
        "slug": slug, "version": 2, "mode": "LIVE", "fixture": False,
        "dataset": spec["dataset"], "dataset_url": f"https://huggingface.co/datasets/{spec['dataset']}",
        "dataset_revision": spec["revision"], "shard": spec["shard"], "license": LICENSE,
        "attribution": f"{spec['dataset']} by NVIDIA, licensed {LICENSE}.",
        "modification_notice": MODIFICATION_NOTICE, "region_label": spec["region_label"],
        "proxy_for": spec["proxy_for"], "size": len(cards), "seed": SEED, "manifest_hash": digest,
    }
    (OUT_DIR / f"{slug}.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download-dir", type=Path, required=True)
    args = parser.parse_args()
    args.download_dir.mkdir(parents=True, exist_ok=True)
    for slug, spec in PACKS.items():
        shard = args.download_dir / f"{slug}.parquet"
        if not shard.exists():
            url = f"https://huggingface.co/datasets/{spec['dataset']}/resolve/{spec['revision']}/{spec['shard']}"
            urllib.request.urlretrieve(url, shard)
        manifest = build(slug, shard)
        print(slug, manifest["size"], manifest["manifest_hash"])


if __name__ == "__main__":
    main()
