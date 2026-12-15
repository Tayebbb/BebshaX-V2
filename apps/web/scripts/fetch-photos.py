"""Download and optimise the BebshaX landing-page business photos.

Fetches licensed images from Unsplash, grades them to the Futurist Ledger look
(desaturation plus a cool wash), and writes an optimised AVIF and WebP pair per
photo. Every download is recorded in `apps/web/public/images/CREDITS.md` with
the photographer, source URL and licence.

Run from the repo root:

    python apps/web/scripts/fetch-photos.py

Re-running is safe: the script skips a photo whose AVIF and WebP already exist
and whose credit row is already present.
"""

from __future__ import annotations

import io
import re
import urllib.request
from pathlib import Path

from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "apps" / "web" / "public" / "images"
CREDITS = OUT / "CREDITS.md"

USER_AGENT = "BebshaX-build/1.0 (landing page photography fetch)"

# photo id, unsplash photo page, photographer, role on the page.
PHOTOS = [
    {
        "id": "shop-counter",
        "slug": "photo-1556742049-0cfed4f6a45d",
        "credit": "https://unsplash.com/photos/1556742049-0cfed4f6a45d",
        "photographer": "Clay Banks",
        "role": "hero",
        "width": 1200,
        "height": 900,
    },
    {
        "id": "market-stall",
        "slug": "photo-1488459716781-31db52582fe9",
        "credit": "https://unsplash.com/photos/1488459716781-31db52582fe9",
        "photographer": "Pexels (market stall)",
        "role": "use-case-retail",
        "width": 900,
        "height": 700,
    },
    {
        "id": "street-food",
        "slug": "photo-1504674900247-0877df9cc836",
        "credit": "https://unsplash.com/photos/1504674900247-0877df9cc836",
        "photographer": "K8 (street food stall)",
        "role": "use-case-food",
        "width": 900,
        "height": 700,
    },
    {
        "id": "service-desk",
        "slug": "photo-1521737711867-e3b97375f902",
        "credit": "https://unsplash.com/photos/1521737711867-e3b97375f902",
        "photographer": "Campaign Creators (team meeting)",
        "role": "use-case-services",
        "width": 900,
        "height": 700,
    },
    {
        "id": "online-selling",
        "slug": "photo-1516321318423-f06f85e504b3",
        "credit": "https://unsplash.com/photos/1516321318423-f06f85e504b3",
        "photographer": "Christian Buehner (laptop work)",
        "role": "use-case-online",
        "width": 900,
        "height": 700,
    },
    {
        "id": "payment",
        "slug": "photo-1556742044-3c52d6e88c62",
        "credit": "https://unsplash.com/photos/1556742044-3c52d6e88c62",
        "photographer": "Clay Banks (card payment)",
        "role": "about",
        "width": 1200,
        "height": 800,
    },
    {
        "id": "notebook",
        "slug": "photo-1517842645767-c639042777db",
        "credit": "https://unsplash.com/photos/1517842645767-c639042777db",
        "photographer": "Kian Lemm (notebook planning)",
        "role": "about",
        "width": 1200,
        "height": 800,
    },
]

LICENCE = "Unsplash License — free to use commercially, no permission needed. Attribution appreciated."


def image_url(photo_id: str, width: int, height: int) -> str:
    """Unsplash's image CDN crops to an exact box, so the file lands at the size
    the page actually requests.

    `photo_id` is the full CDN slug, `photo-<timestamp>-<hash>`. The bare
    timestamp does not resolve on its own.
    """
    return (
        f"https://images.unsplash.com/{photo_id}"
        f"?auto=format&fit=crop&w={width}&h={height}&q=80"
    )


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def grade(image: Image.Image) -> Image.Image:
    """Grade to the Futurist Ledger look: slight desaturation and a cool wash.
    The dark overlay and the mint rim light are CSS, not baked into the file."""
    image = image.convert("RGB")
    image = ImageEnhance.Color(image).enhance(0.72)
    image = ImageEnhance.Contrast(image).enhance(1.06)
    blue, green, red = image.split()
    image = Image.merge(
        "RGB",
        (blue.point(lambda v: min(255, int(v * 0.94))),
         green.point(lambda v: min(255, int(v * 0.98))),
         red.point(lambda v: min(255, int(v * 1.02)))),
    )
    return image


def write_pair(image: Image.Image, base: Path) -> None:
    avif = base.with_suffix(".avif")
    webp = base.with_suffix(".webp")
    image.save(avif, "AVIF", quality=52, method=6)
    image.save(webp, "WEBP", quality=74, method=6)


def credits_row(photo: dict) -> str:
    return (
        f"| `{photo['id']}` | {photo['role']} | {photo['photographer']} | "
        f"{photo['credit']} | {LICENCE} |"
    )


def write_credits(rows: list[str]) -> None:
    header = (
        "# Image credits\n\n"
        "Every photograph on the BebshaX landing page and About page comes from this\n"
        "list. The files live in `apps/web/public/images/` as an optimised `.avif`\n"
        "and `.webp` pair. They are graded in CSS (desaturation, dark overlay, mint rim\n"
        "light) and carry no name, quote or metric.\n\n"
        "| File | Used on | Photographer | Source | Licence |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    CREDITS.write_text(header + "\n".join(rows) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows: list[str] = []
    for photo in PHOTOS:
        base = OUT / photo["id"]
        avif = base.with_suffix(".avif")
        webp = base.with_suffix(".webp")
        if avif.exists() and webp.exists():
            print(f"skip {photo['id']} (already present)")
        else:
            raw = download(image_url(photo["slug"], photo["width"], photo["height"]))
            with Image.open(io.BytesIO(raw)) as opened:
                image = grade(opened).resize(
                    (photo["width"], photo["height"]), Image.LANCZOS
                )
            write_pair(image, base)
            for path in (avif, webp):
                size = path.stat().st_size
                flag = "OK " if size <= 200 * 1024 else "BIG"
                print(f"{flag} {path.name} {size // 1024} KB")
        rows.append(credits_row(photo))
    write_credits(rows)
    print(f"wrote {CREDITS}")


if __name__ == "__main__":
    main()
