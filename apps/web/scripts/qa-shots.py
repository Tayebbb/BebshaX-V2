"""Capture the screens changed in Phase 11 for visual review.

Run with Python Playwright against a local mock Vite server:

    $env:BEBSHAX_QA_BASE='http://127.0.0.1:5173'
    python apps/web/scripts/qa-shots.py
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright

base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
REPO_ROOT = Path(__file__).resolve().parents[3]
shots = Path(
    os.getenv("BEBSHAX_QA_SHOTS", str(REPO_ROOT / "handoffs/screens/phase11"))
).resolve()

# name, path, role, width, state
targets = [
    ("landing-1440-dark", "/", "visitor", 1440, "dark-en"),
    ("landing-390-dark", "/", "visitor", 390, "dark-en"),
    ("studies-1440-dark", "/studies", "founder", 1440, "dark-en"),
    ("wizard-1440-dark", "/studies", "founder", 1440, "dark-en"),
    ("wizard-390-dark", "/studies", "founder", 390, "dark-en"),
    ("plan-1440-dark", "/studies/std_DemoEN/plan/run_DemoEN", "founder", 1440, "dark-en"),
    ("run-1440-dark", "/runs/run_DemoEN", "judge", 1440, "dark-en"),
    ("brief-1440-light", "/runs/run_DemoEN/brief", "judge", 1440, "light-en"),
    ("brief-390-light", "/runs/run_DemoEN/brief", "judge", 390, "light-en"),
    ("evidence-1440-dark", "/runs/run_DemoEN/evidence", "judge", 1440, "dark-en"),
]


async def main():
    shots.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for name, path, role, width, state in targets:
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            await page.goto(
                f"{base}{path}?role={role}&state={state}", wait_until="domcontentloaded"
            )
            await page.wait_for_timeout(1400)
            if name.startswith("wizard"):
                await page.get_by_role("button", name="New study").click()
                await page.wait_for_timeout(700)
            shot = shots / f"{name}.png"
            await page.screenshot(path=str(shot), full_page=False)
            print(f"  {name} -> {shot}")
            await context.close()
        await browser.close()
    print(f"\nWrote {len(targets)} screenshots to {shots}")


asyncio.run(main())
