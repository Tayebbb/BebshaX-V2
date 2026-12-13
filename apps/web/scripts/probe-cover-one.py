"""Single-element diagnostic: report exactly what covers a focused control."""

import asyncio
import os

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")

PROBE = """() => {
  const e = document.activeElement
  if (e === document.body || e === document.documentElement) return {key: -1}
  const r = e.getBoundingClientRect()
  const out = []
  for (const [x, y] of [[0.2, 0.3], [0.5, 0.5], [0.8, 0.7]]) {
    const px = r.x + r.width * x
    const py = r.y + r.height * y
    const q = document.elementFromPoint(px, py)
    out.push({
      pt: [Math.round(px), Math.round(py)],
      hit: q ? (e === q || e.contains(q) ? 'SELF' : (q.getAttribute('aria-label') || q.tagName + '.' + String(q.className).slice(0, 40))) : 'null',
      hitPos: q ? getComputedStyle(q).position : '-',
      hitZ: q ? getComputedStyle(q).zIndex : '-',
    })
  }
  return {
    key: [...document.querySelectorAll('*')].indexOf(e),
    name: e.getAttribute('aria-label') || (e.innerText || '').trim().slice(0, 40) || e.tagName,
    rect: { t: Math.round(r.top), b: Math.round(r.bottom), l: Math.round(r.left), w: Math.round(r.width) },
    scrollY: Math.round(window.scrollY),
    innerH: window.innerHeight,
    out,
  }
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(
            viewport={"width": 1200, "height": 900}, reduced_motion="reduce"
        )
        page = await context.new_page()
        for path, ready in [
            ("/studies/new?role=founder", "main h1"),
            ("/runs/run_DemoEN?role=judge", "main h1"),
        ]:
            await page.goto(BASE + path, wait_until="domcontentloaded")
            await page.wait_for_selector(ready, timeout=9000)
            await page.evaluate("document.fonts.ready")
            print("=== ", path)
        seen = set()
        for _ in range(220):
            await page.keyboard.press("Tab")
            node = await page.evaluate(PROBE)
            if node["key"] == -1:
                if seen:
                    break
                continue
            if node["key"] in seen:
                break
            seen.add(node["key"])
            if any(item["hit"] != "SELF" for item in node["out"]):
                print("---", node["name"], node["rect"], "scrollY", node["scrollY"], "innerH", node["innerH"])
                for item in node["out"]:
                    print("    ", item)
                tail = await page.evaluate("""() => ({
                  scrollY: Math.round(window.scrollY),
                  maxScroll: Math.round(document.documentElement.scrollHeight - window.innerHeight),
                  docH: Math.round(document.documentElement.scrollHeight),
                  mainPadBottom: (() => {
                    const m = document.querySelector('.app-main')
                    return m ? getComputedStyle(m).paddingBottom : 'no main'
                  })(),
                  barTop: (() => {
                    const b = document.querySelector('.next-step-bar--pinned')
                    return b ? Math.round(b.getBoundingClientRect().top) : 'no bar'
                  })(),
                })""")
                print("    TAIL", tail)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
