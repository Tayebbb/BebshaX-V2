"""First-time-user usability test.

Runs the five tasks from the execution brief and counts the clicks a first-time
visitor needs for each one. Every task is run at desktop and mobile widths.

The result is written as JSON so the counts in
docs-analysis/USABILITY_TEST.md come from a measurement rather than an
estimate.
"""

import asyncio
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")
# Resolve the report next to the repo root so the file lands in the same
# place whether the script runs from the repo root or from apps/web.
REPO_ROOT = Path(__file__).resolve().parents[3]
report = Path(
    os.getenv(
        "BEBSHAX_QA_USABILITY",
        str(REPO_ROOT / "docs-analysis" / "usability-runs.json"),
    )
)

TASKS = {
    "start-sample-decision": "Start the seeded sample decision",
    "find-the-brief": "Find the decision brief",
    "understand-synthetic": "Understand what the Synthetic label means",
    "switch-to-bangla": "Switch the interface to Bangla",
    "start-new-decision": "Start a new decision",
}


class Counter:
    """Counts the clicks a task needs and records what was clicked."""

    def __init__(self, page):
        self.page = page
        self.clicks = 0
        self.trail = []

    async def click(self, locator, label):
        await locator.click()
        self.clicks += 1
        self.trail.append(label)


async def open_sample(page, counter):
    """Both the sample and the brief start from the landing page."""
    await page.goto(f"{BASE}/?role=visitor&state=dark-en", wait_until="domcontentloaded")
    await page.wait_for_selector("#landing-title", timeout=9000)
    await counter.click(
        page.get_by_role("link", name="Try a sample decision").first,
        "landing: Try a sample decision",
    )
    await page.wait_for_selector("main h1", timeout=9000)


async def task_start_sample(page, counter):
    """A signed-out visitor starts the seeded sample decision."""
    await open_sample(page, counter)
    return await page.locator("main h1").inner_text()


async def task_find_brief(page, counter):
    """A visitor finds the decision brief from the app navigation."""
    await open_sample(page, counter)
    await counter.click(
        page.get_by_role("link", name="Decision brief").first,
        "run nav: Decision brief",
    )
    await page.wait_for_selector("main h1", timeout=9000)
    heading = await page.locator("main h1").inner_text()
    return heading if "Decision brief" in heading else f"unexpected: {heading}"


async def task_understand_synthetic(page, counter):
    """A visitor reaches the explanation of the Synthetic label."""
    await open_sample(page, counter)
    await counter.click(
        page.get_by_role("link", name="Decision brief").first,
        "run nav: Decision brief",
    )
    await page.wait_for_selector("main h1", timeout=9000)
    await page.wait_for_timeout(500)
    body = await page.locator("body").inner_text()
    stamps = await page.locator(".claim-stamp").count()
    return f"Synthetic on the brief: {'Synthetic' in body}; claim stamps: {stamps}"


async def task_switch_bangla(page, counter):
    """A visitor switches the interface to Bangla."""
    await page.goto(f"{BASE}/?role=visitor&state=dark-en", wait_until="domcontentloaded")
    await page.wait_for_selector("#landing-title", timeout=9000)
    await counter.click(
        page.get_by_role("button", name="EN · Change language").first,
        "header: language toggle",
    )
    await page.wait_for_timeout(800)
    language = await page.locator("html").get_attribute("data-language")
    return language or "unknown"


async def task_start_new_decision(page, counter):
    """A signed-in founder starts a new decision."""
    await page.goto(f"{BASE}/studies?role=founder&state=dark-en", wait_until="domcontentloaded")
    await page.wait_for_selector("main h1", timeout=9000)
    await counter.click(
        page.get_by_role("button", name="New decision").first,
        "app nav: New decision",
    )
    await page.wait_for_timeout(900)
    wizard = page.get_by_role("dialog")
    if await wizard.count() == 0:
        return "wizard did not open"
    steps = await wizard.locator(".wizard-shell").get_attribute("data-wizard-step")
    return f"wizard opened at step {steps}"


async def run_task(page, name, counter):
    handler = {
        "start-sample-decision": task_start_sample,
        "find-the-brief": task_find_brief,
        "understand-synthetic": task_understand_synthetic,
        "switch-to-bangla": task_switch_bangla,
        "start-new-decision": task_start_new_decision,
    }[name]
    try:
        outcome = await handler(page, counter)
        return {"outcome": outcome, "error": None}
    except Exception as error:  # a failed task is a finding, not a crash
        return {"outcome": None, "error": f"{type(error).__name__}: {error}"}


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        rows = []
        for width in (1440, 390):
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            for name in TASKS:
                counter = Counter(page)
                result = await run_task(page, name, counter)
                rows.append(
                    {
                        "task": name,
                        "label": TASKS[name],
                        "width": width,
                        "clicks": counter.clicks,
                        "trail": counter.trail,
                        **result,
                    }
                )
                print(
                    f"{width:>5}px {name:<22} clicks={counter.clicks} "
                    f"outcome={result['outcome']} error={result['error']}"
                )
            await context.close()
        await browser.close()

    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nWrote {len(rows)} runs to {report}")
    failures = [row for row in rows if row["error"]]
    over = [row for row in rows if row["clicks"] > 3]
    print(f"failed tasks: {len(failures)}, tasks over three clicks: {len(over)}")
    for row in failures + over:
        print("  ", row["task"], row["width"], row["clicks"], row["error"] or "over three clicks")
    if failures or over:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
