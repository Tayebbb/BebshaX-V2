"""Subset the Bengali face down to the brand glyph.

The brand mark is the single Bengali letter "ব". Rendering it with the full
Bengali face pulls a 90 KB webfont into the English landing page for one
glyph. This script writes a tiny face that carries only the characters the
brand mark uses, so the English page loads a few kilobytes instead.

Run it once; the output file is committed.
"""

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FONT_DIR = Path(__file__).resolve().parents[1] / "public" / "fonts"

# The characters the brand mark can render.
BRAND_CHARS = "ব"


def main() -> int:
    source = FONT_DIR / "hind-siliguri-bn-700.woff2"
    target = FONT_DIR / "hind-siliguri-brand.woff2"
    if not source.exists():
        print("missing source font:", source)
        return 1

    options = subset.Options()
    options.flavor = "woff2"
    options.desubroutinize = True
    options.drop_tables += ["DSIG"]
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.notdef_outline = True
    options.recalc_bounds = True

    font = TTFont(source)
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(text=BRAND_CHARS)
    subsetter.subset(font)
    font.flavor = "woff2"
    font.save(target)
    glyphs = len(font.getGlyphOrder())
    font.close()

    before = source.stat().st_size
    after = target.stat().st_size
    print(
        f"{source.name} {before/1024:.1f} KB -> {target.name} {after/1024:.1f} KB "
        f"({glyphs} glyphs, {100 - after/before*100:.1f}% smaller)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
