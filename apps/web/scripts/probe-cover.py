"""Diagnostic: identify which element covers a focused control.

Walks the tab order, and for any focusable element that is not painted at its
own centre, reports the element that is actually on top at that point.
"""

import asyncio
import os

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")

ROUTES = [
    ("study-new", "/studies/new?role=founder", "main h1"),
    ("run", "/runs/run_DemoEN?role=judge", "main h1"),
    ("brief", "/runs/run_DemoEN/brief?role=judge", "main h1"),
]

SAMPLE = """() => {
  const e = document.activeElement
  if (e === document.body || e === document.documentElement) return null
  const r = e.getBoundingClientRect()
  const s = getComputedStyle(e)
  const points = [[0.2, 0.3], [0.5, 0.5], [0.8, 0.7]]
  const covers = []
  let allCovered = true
  for (const [x, y] of points) {
    const q = document.elementFromPoint(r.x + r.width * x, r.y + r.height * y)
    if (q && (e === q || e.contains(q))) continue
    allCovered = false
    covers.push({
      at: [Math.round(r.x + r.width * x), Math.round(r.y + r.height * y)],
      top: q ? (q.getAttribute('aria-label') || q.className || q.tagName) : 'none',
      topTag: q ? q.tagName : 'none',
      topPos: q ? getComputedStyle(q).position : 'none',
      topZ: q ? getComputedStyle(q).zIndex : 'none',
    })
  }
  return {
    name: e.getAttribute('aria-label') || (e.innerText || '').trim().slice(0, 40) || e.tagName,
    key: [...document.querySelectorAll('*')].indexOf(e),
    rect: { t: Math.round(r.top), b: Math.round(r.bottom), h: Math.round(r.height) },
    obscured: allCovered,
    covers,
    cls: String(e.className).slice(0, 50),
  }
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for width in (320, 1200):
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            for name, path, ready in ROUTES:
                await page.goto(BASE + path, wait_until="domcontentloaded")
                await page.wait_for_selector(ready, timeout=9000)
                await page.evaluate("document.fonts.ready")
                seen = set()
                for _ in range(220):
                    await page.keyboard.press("Tab")
                    node = await page.evaluate(SAMPLE)
                    if node is None:
                        if seen:
                            break
                        continue
                    if node["key"] in seen:
                        break
                    seen.add(node["key"])
                    if node["obscured"]:
                        print(f"--- {width} {name}: {node['name']} rect={node['rect']}")
                        print(f"    cls={node['cls']}")
                        for cover in node["covers"]:
                            print(f"    covered at {cover['at']} by {cover['topTag']}.{cover['top']} pos={cover['topPos']} z={cover['topZ']}")
            await context.close()
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
