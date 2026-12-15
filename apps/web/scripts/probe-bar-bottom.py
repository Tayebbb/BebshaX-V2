"""Pinned NextStepBar geometry probe.

Confirms the bar sits on the viewport floor on a short page and stays on the
floor while a tall page scrolls, at desktop and mobile widths.
"""

import asyncio
import os

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")

ROUTES = [
    ("brief", "/runs/run_DemoEN/brief?role=judge"),
    ("run", "/runs/run_DemoEN?role=judge"),
    ("studies", "/studies?role=founder"),
    ("form", "/studies/std_DemoEN/edit?role=founder"),
]

MEASURE = """() => {
  const bar = document.querySelector('.next-step-bar--pinned')
  if (!bar) return null
  const r = bar.getBoundingClientRect()
  const action = bar.querySelector('.next-step-bar-action')
  const ar = action ? action.getBoundingClientRect() : null
  const tab = document.querySelector('.app-tab-bar')
  const tr = tab ? tab.getBoundingClientRect() : null
  const tabShown = tab ? getComputedStyle(tab).display !== 'none' && tr.height > 0 : false
  return {
    barTop: Math.round(r.top),
    barBottom: Math.round(r.bottom),
    barHeight: Math.round(r.height),
    viewportH: window.innerHeight,
    scrollY: Math.round(window.scrollY),
    maxScroll: Math.round(document.documentElement.scrollHeight - window.innerHeight),
    docH: Math.round(document.documentElement.scrollHeight),
    actionText: action ? (action.innerText || '').trim() : null,
    actionVisible: ar ? ar.width > 0 && ar.height > 0 : false,
    tabShown,
    tabTop: tabShown ? Math.round(tr.top) : null,
    tabBottom: tabShown ? Math.round(tr.bottom) : null,
  }
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        failures = 0
        for width, height in ((320, 844), (390, 844), (768, 900), (1440, 900)):
            context = await browser.new_context(
                viewport={"width": width, "height": height}, reduced_motion="reduce"
            )
            page = await context.new_page()
            for name, path in ROUTES:
                await page.goto(BASE + path, wait_until="domcontentloaded")
                await page.wait_for_selector("main h1", timeout=9000)
                await page.evaluate("document.fonts.ready")
                top = await page.evaluate(MEASURE)
                if top is None:
                    continue
                # Scroll to the bottom and measure again: a fixed bar must not
                # move with the page.
                await page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                await page.wait_for_timeout(300)
                bottom = await page.evaluate(MEASURE)
                gap = top["viewportH"] - top["barBottom"]
                gap_bottom = bottom["viewportH"] - bottom["barBottom"]
                # On mobile the tab bar is the floor, so the next-step bar rests
                # on top of it. On desktop the bar rests on the viewport floor.
                if top["tabShown"]:
                    floor_gap = top["tabTop"] - top["barBottom"]
                    scrolled_floor_gap = bottom["tabTop"] - bottom["barBottom"]
                else:
                    floor_gap = top["viewportH"] - top["barBottom"]
                    scrolled_floor_gap = bottom["viewportH"] - bottom["barBottom"]
                print(
                    f"{width}x{height} {name} barTop={top['barTop']} barBottom={top['barBottom']} "
                    f"floorGap={floor_gap} scrolledFloorGap={scrolled_floor_gap} "
                    f"action={top['actionText']!r} visible={top['actionVisible']}"
                )
                if floor_gap != 0:
                    print("   FAIL: bar is not resting on the floor")
                    failures += 1
                if scrolled_floor_gap != floor_gap:
                    print("   FAIL: bar moved while scrolling")
                    failures += 1
                if top["actionText"] is None:
                    print("   FAIL: pinned bar has no next action")
                    failures += 1
            await context.close()
        await browser.close()
        print(f"failures: {failures}")
        if failures:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
