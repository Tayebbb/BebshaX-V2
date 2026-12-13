"""Capture the app surfaces for visual review.

Covers Today, Decisions, the analysis overview, the decision brief, the
sources ledger and the simulated customer at desktop and mobile widths, in
dark and light, and in English and Bangla. Overflow, console errors and
undecoded images fail the run.
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright

base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
REPO_ROOT = Path(__file__).resolve().parents[3]
shots = Path(
    os.getenv("BEBSHAX_QA_SHOTS", str(REPO_ROOT / "handoffs/screens/stage5"))
).resolve()

TARGETS = [
    ("today", "/studies?role=founder"),
    ("decisions", "/decisions?role=founder"),
    ("analysis", "/runs/run_DemoEN?role=judge"),
    ("brief", "/runs/run_DemoEN/brief?role=judge"),
    ("sources", "/runs/run_DemoEN/evidence?role=judge"),
    ("customer", "/runs/run_DemoEN/personas/per_Prototype01?role=judge"),
]
WIDTHS = [(1440, "desktop"), (390, "mobile")]
STATES = ["dark-en", "light-en", "dark-bn"]


async def main():
    shots.mkdir(parents=True, exist_ok=True)
    failures = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for width, size in WIDTHS:
            for state in STATES:
                for name, path in TARGETS:
                    context = await browser.new_context(
                        viewport={"width": width, "height": 900},
                        reduced_motion="reduce",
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
                        f"{base}{path}&state={state}", wait_until="domcontentloaded"
                    )
                    await page.wait_for_selector("main h1", timeout=15000)
                    await page.evaluate("document.fonts.ready")
                    await page.evaluate(
                        """async () => {
                          const step = window.innerHeight
                          for (let y = 0; y < document.body.scrollHeight; y += step) {
                            window.scrollTo(0, y)
                            await new Promise(resolve => setTimeout(resolve, 100))
                          }
                          window.scrollTo(0, 0)
                          await new Promise(resolve => setTimeout(resolve, 200))
                        }"""
                    )
                    await page.wait_for_function(
                        "Array.from(document.images).every(img => img.complete)",
                        timeout=15000,
                    )
                    await page.wait_for_timeout(300)
                    shot = shots / f"{name}-{size}-{state}.png"
                    await page.screenshot(path=str(shot), full_page=True)
                    overflow = await page.evaluate(
                        "document.documentElement.scrollWidth - window.innerWidth"
                    )
                    broken = await page.evaluate(
                        """() => Array.from(document.images)
                          .filter(img => !img.complete || img.naturalWidth === 0).length"""
                    )
                    status = "ok"
                    if overflow > 0 or errors or broken:
                        status = f"FAIL overflow={overflow} errors={errors[:2]} broken={broken}"
                        failures += 1
                    print(f"  {shot.name} {status}")
                    await context.close()
        await browser.close()
    print(f"\nWrote screenshots to {shots}")
    if failures:
        print(f"{failures} screen(s) failed")
        raise SystemExit(1)


asyncio.run(main())
