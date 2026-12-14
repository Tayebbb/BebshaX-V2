"""Create responsive variants of the landing photographs.

A phone renders the hero photograph at roughly half the width of a desktop
browser. Serving the desktop file to both wastes bandwidth on the connection
that can least afford it, and it delays the largest contentful paint.

Two variants are written next to every original:

``-sm``
    600px wide. A phone at one device pixel per CSS pixel renders the hero
    at about 360 CSS pixels, so this is the file such a phone wants.

``-md``
    900px wide. A phone at two device pixels per CSS pixel renders the hero
    at about 720 device pixels, so this is the file such a phone wants. The
    600px variant is too narrow for it, and without a 900px candidate the
    browser falls back to the full-size file, which is several times larger.
    That is what made the preload on the landing page a waste: the preload
    named the 600px file and the browser then asked for the 1200px one.

The picture element names the three files with their true widths, so the
browser picks the smallest one that covers the screen it is drawing on.

Run it once; the output files are committed.
"""

import sys
from pathlib import Path

from PIL import Image

IMAGE_DIR = Path(__file__).resolve().parents[1] / "public" / "images"

# The width of each variant, and the format and quality each is written in.
VARIANTS = (
    ("-sm", 600, ("avif", "AVIF", 55), ("webp", "WEBP", 72)),
    ("-md", 900, ("avif", "AVIF", 55), ("webp", "WEBP", 72)),
)


def main() -> int:
    if not IMAGE_DIR.exists():
        print("missing image directory:", IMAGE_DIR)
        return 1
    count = 0
    for source in sorted(IMAGE_DIR.glob("*.avif")):
        stem = source.stem
        if stem.endswith("-sm") or stem.endswith("-md"):
            # Skip the variants this script already wrote.
            continue
        image = Image.open(source)
        for suffix, target_width, avif, webp in VARIANTS:
            for extension, fmt, quality in (avif, webp):
                target = source.with_name(f"{stem}{suffix}.{extension}")
                if image.width <= target_width:
                    # Already small enough; copy it so the srcset stays uniform.
                    image.save(target, format=fmt, quality=quality)
                    print(f"{source.name} -> {target.name} (copied, {image.width}px)")
                    count += 1
                    continue
                height = round(image.height * target_width / image.width)
                small = image.resize((target_width, height), Image.LANCZOS)
                small.save(target, format=fmt, quality=quality)
                print(
                    f"{source.name} -> {target.name} "
                    f"({image.width}x{image.height} -> {target_width}x{height}, "
                    f"{source.stat().st_size/1024:.1f} KB -> {target.stat().st_size/1024:.1f} KB)"
                )
                count += 1
    print(f"\nWrote {count} variants to {IMAGE_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
