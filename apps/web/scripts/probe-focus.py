"""Keyboard traversal probe.

Walks the tab order on each decision surface and reports any focusable
element that is hidden, covered by another element, or shows no visible focus
indicator. Run with the dev server already listening on port 5173.
"""

import asyncio
import os
import sys

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")

ROUTES = [
    ("studies", "/studies?role=founder", "main h1"),
    ("study-new", "/studies/new?role=founder", "main h1"),
    ("run", "/runs/run_DemoEN?role=judge", "main h1"),
    ("brief", "/runs/run_DemoEN/brief?role=judge", "main h1"),
    ("evidence", "/runs/run_DemoEN/evidence?role=judge", "main h1"),
    ("persona", "/runs/run_DemoEN/personas/per_Prototype01?role=judge", "main h1"),
    ("gallery", "/_gallery?role=founder", "main h1"),
]

SAMPLE = """() => {
  const e = document.activeElement
  if (e === document.body || e === document.documentElement) return null
  const r = e.getBoundingClientRect()
  const s = getComputedStyle(e)
  const sample = [[0.2, 0.3], [0.5, 0.5], [0.8, 0.7]].some(([x, y]) => {
    const q = document.elementFromPoint(r.x + r.width * x, r.y + r.height * y)
    return q && (e === q || e.contains(q))
  })
  return {
    name: e.getAttribute('aria-label') || (e.innerText || '').trim().slice(0, 40) || e.tagName,
    key: [...document.querySelectorAll('*')].indexOf(e),
    hidden: !!e.closest('[aria-hidden="true"],[inert]'),
    indicator: e.matches(':focus-visible') && (s.outlineStyle !== 'none' || s.boxShadow !== 'none'),
    obscured: !sample,
    cls: String(e.className).slice(0, 45),
  }
}"""


async def probe(page, name, path, ready):
    await page.goto(BASE + path, wait_until="domcontentloaded")
    await page.wait_for_selector(ready, timeout=9000)
    await page.evaluate("document.fonts.ready")
    seen = set()
    issues = []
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
        flags = []
        if node["hidden"]:
            flags.append("hidden")
        if node["obscured"]:
            flags.append("obscured")
        if not node["indicator"]:
            flags.append("no-indicator")
        if flags:
            issues.append((node["name"], ",".join(flags), node["cls"]))
    return seen, issues


async def main():
    widths = [int(value) for value in sys.argv[1:]] or [320, 1200]
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        total = 0
        for width in widths:
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            for name, path, ready in ROUTES:
                # The gallery is the component showcase, and it exists only in
                # a development build: the route is behind
                # `import.meta.env.DEV`, so a production build answers it with
                # the not-found page. The route is skipped when it is not
                # there, rather than reported as a focus problem.
                if name == "gallery":
                    await page.goto(BASE + path, wait_until="domcontentloaded")
                    await page.wait_for_timeout(1500)
                    if await page.locator(ready).count() == 0:
                        continue
                seen, issues = await probe(page, name, path, ready)
                total += len(issues)
                print(f"{width} {name} keys={len(seen)} issues={len(issues)}")
                for issue in issues[:8]:
                    print("   ", issue)
            await context.close()
        await browser.close()
        print(f"total focus issues: {total}")
        if total:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
