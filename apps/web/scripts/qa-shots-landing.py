"""Capture the landing and About screens for visual review and overflow checks.

Run with Python Playwright against a local mock Vite server:

    $env:BEBSHAX_QA_BASE='http://127.0.0.1:5173'
    python apps/web/scripts/qa-shots-landing.py

The script fails with a non-zero exit status if any screen has a horizontal
overflow or a page error, so it can be used as a gate rather than only as a
screenshot helper.
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright

base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
REPO_ROOT = Path(__file__).resolve().parents[3]
shots = Path(
    os.getenv("BEBSHAX_QA_SHOTS", str(REPO_ROOT / "handoffs/screens/stage3"))
).resolve()

# name, path, role, width, state, full page
targets = [
    ("landing-1440-dark", "/", "visitor", 1440, "dark-en", True),
    ("landing-1440-light", "/", "visitor", 1440, "light-en", True),
    ("landing-1440-bn", "/", "visitor", 1440, "dark-bn", True),
    ("landing-768-dark", "/", "visitor", 768, "dark-en", True),
    ("landing-768-bn", "/", "visitor", 768, "dark-bn", True),
    ("landing-390-dark", "/", "visitor", 390, "dark-en", True),
    ("landing-390-light", "/", "visitor", 390, "light-en", True),
    ("landing-390-bn", "/", "visitor", 390, "dark-bn", True),
    ("about-1440-dark", "/about", "visitor", 1440, "dark-en", True),
    ("about-1440-light", "/about", "visitor", 1440, "light-en", True),
    ("about-1440-bn", "/about", "visitor", 1440, "dark-bn", True),
    ("about-768-dark", "/about", "visitor", 768, "dark-en", True),
    ("about-390-dark", "/about", "visitor", 390, "dark-en", True),
    ("about-390-light", "/about", "visitor", 390, "light-en", True),
    ("about-390-bn", "/about", "visitor", 390, "dark-bn", True),
]


async def main():
    shots.mkdir(parents=True, exist_ok=True)
    failures = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for name, path, role, width, state, full in targets:
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "console",
                lambda message: (
                    errors.append(message.text) if message.type == "error" else None
                ),
            )
            await page.goto(
                f"{base}{path}?role={role}&state={state}", wait_until="domcontentloaded"
            )
            await page.wait_for_timeout(1200)
            await page.evaluate("document.fonts.ready")
            # A full-page capture does not trigger lazy loading, so every
            # below-the-fold photograph would be captured as an empty tile.
            # Scrolling the page first makes each lazy image request its file.
            await page.evaluate(
                """async () => {
                  const step = window.innerHeight
                  for (let y = 0; y < document.body.scrollHeight; y += step) {
                    window.scrollTo(0, y)
                    await new Promise(resolve => setTimeout(resolve, 120))
                  }
                  window.scrollTo(0, 0)
                  await new Promise(resolve => setTimeout(resolve, 200))
                }"""
            )
            await page.wait_for_function(
                "Array.from(document.images).every(img => img.complete)", timeout=15000
            )
            await page.wait_for_timeout(300)
            shot = shots / f"{name}.png"
            await page.screenshot(path=str(shot), full_page=full)
            # innerWidth is a window property. Reading it off
            # documentElement gives undefined, and the subtraction yields NaN.
            overflow = await page.evaluate(
                "document.documentElement.scrollWidth - window.innerWidth"
            )
            # A photograph that did not decode would still capture as a blank
            # tile, so the gate checks the pixels, not just the request.
            broken = await page.evaluate(
                """() => Array.from(document.images)
                  .filter(img => !img.complete || img.naturalWidth === 0)
                  .map(img => img.currentSrc || img.src)"""
            )
            print(
                f"  {name} -> {shot.name} overflow={overflow} "
                f"errors={len(errors)} brokenImages={len(broken)}"
            )
            for error in errors[:3]:
                print(f"    {error}")
            for source in broken[:3]:
                print(f"    IMAGE DID NOT LOAD: {source}")
            if overflow > 0:
                print(f"    HORIZONTAL OVERFLOW: {overflow}px")
                failures += 1
            if errors:
                failures += 1
            if broken:
                failures += 1
            await context.close()
        await browser.close()
    print(f"\nWrote {len(targets)} screenshots to {shots}")
    if failures:
        print(f"{failures} screen(s) with overflow or console errors")
        raise SystemExit(1)


asyncio.run(main())
