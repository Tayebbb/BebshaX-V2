#!/usr/bin/env python3
"""Probe the Stage 5 brief and NextStepBar behaviour.

Checks, against a running dev server:
  * the brief shows a recommendation card at the top;
  * the Claim Stamps sit in the margin beside the reading column;
  * the reading column is at most 720px wide;
  * the NextStepBar sits at the bottom of the viewport on a short page, and
    stays on screen while a tall page scrolls;
  * the plain-language stepper names the four stages and says the page can be
    left.

Run:  python apps/web/scripts/probe-brief.py
"""

import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")


async def main() -> int:
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # --- Brief --------------------------------------------------------
        await page.goto(f"{BASE}/runs/run_DemoEN/brief?role=judge&state=dark-en", wait_until="networkidle")
        await page.wait_for_selector(".run-claim", timeout=15000)

        recommendation = await page.locator("[data-recommendation]").count()
        results.append({"check": "brief shows a recommendation card", "count": recommendation, "pass": recommendation == 1})

        margin = await page.locator("[data-margin-stamps]").count()
        results.append({"check": "brief shows margin Claim Stamps", "count": margin, "pass": margin > 0})

        # The margin stamp must sit beside the prose, not inside it: on a wide
        # screen its left edge is to the left of the claim text.
        layout = await page.evaluate("""() => {
          const stamp = document.querySelector('[data-margin-stamps]');
          const claim = document.querySelector('.run-claim');
          if (!stamp || !claim) return null;
          const s = stamp.getBoundingClientRect();
          const c = claim.getBoundingClientRect();
          const prose = claim.querySelector('.run-prose');
          const p = prose ? prose.getBoundingClientRect() : null;
          return { stampLeft: s.left, proseLeft: p ? p.left : null, claimLeft: c.left };
        }""")
        beside = bool(layout and layout["proseLeft"] is not None and layout["stampLeft"] < layout["proseLeft"])
        results.append({"check": "Claim Stamps sit in the margin, not in the prose", "layout": layout, "pass": beside})

        # The reading column is capped at 720px.
        reading = await page.evaluate("""() => {
          const prose = document.querySelector('.run-prose');
          if (!prose) return null;
          return prose.getBoundingClientRect().width;
        }""")
        results.append({"check": "reading column <= 720px", "width": reading, "pass": reading is not None and reading <= 721})

        # --- NextStepBar on a short page ----------------------------------
        await page.goto(f"{BASE}/runs/run_DemoEN/brief?role=judge&state=dark-en", wait_until="networkidle")
        await page.wait_for_selector(".next-step-bar", timeout=15000)
        await page.wait_for_timeout(800)
        bar = await page.evaluate("""() => {
          const el = document.querySelector('.next-step-bar');
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return { bottom: r.bottom, top: r.top, viewport: window.innerHeight, height: r.height };
        }""")
        # The bar's bottom edge must reach the viewport floor (or within a few
        # pixels of it) when the page is shorter than the viewport.
        pinned = bool(bar and bar["bottom"] >= bar["viewport"] - 4)
        results.append({"check": "NextStepBar sits at the viewport bottom on a short page", "bar": bar, "pass": pinned})

        # One primary action only: the bar must not carry a second mint pill.
        primaries = await page.locator(".next-step-bar .study-primary").count()
        results.append({"check": "NextStepBar carries a single primary action", "count": primaries, "pass": primaries <= 1})

        # --- NextStepBar stays on screen while scrolling a tall page ------
        await page.goto(f"{BASE}/runs/run_DemoEN/evidence?role=judge&state=dark-en", wait_until="networkidle")
        await page.wait_for_selector(".next-step-bar", timeout=15000)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(600)
        sticky = await page.evaluate("""() => {
          const el = document.querySelector('.next-step-bar');
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return { bottom: r.bottom, viewport: window.innerHeight };
        }""")
        on_screen = bool(sticky and sticky["bottom"] <= sticky["viewport"] + 2 and sticky["bottom"] > sticky["viewport"] - 200)
        results.append({"check": "NextStepBar stays on screen when a tall page scrolls", "bar": sticky, "pass": on_screen})

        # --- Plain-language stepper ---------------------------------------
        await page.goto(f"{BASE}/runs/run_DemoEN?role=judge&state=dark-en", wait_until="networkidle")
        await page.wait_for_selector("[data-plain-stepper]", timeout=15000)
        stepper = await page.locator("[data-plain-stepper]").inner_text()
        can_leave = "leave this page" in stepper.lower()
        stages_ok = all(word in stepper for word in ("Queued", "Simulating customers", "Checking sources", "Writing the brief"))
        results.append({"check": "plain stepper names the four stages", "text": stepper[:200], "pass": stages_ok})
        results.append({"check": "plain stepper says the page can be left", "pass": can_leave})

        # --- Interval chart ------------------------------------------------
        # The chart lives in a collapsed section. Open it and confirm the bars
        # paint and that the axis carries option names rather than raw ids.
        await page.goto(f"{BASE}/runs/run_DemoEN/brief?role=judge&state=dark-en", wait_until="networkidle")
        await page.wait_for_selector("main h1", timeout=15000)
        summary = page.locator("summary", has_text="Simulated panel intervals").first
        if await summary.count():
            await summary.click()
            await page.wait_for_timeout(1200)
        chart = await page.evaluate("""() => {
          const bars = [...document.querySelectorAll('.recharts-bar-rectangle')];
          const painted = bars.filter(b => {
            const r = b.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          });
          // Recharts renders the category tick values straight into the
          // surface, so read them from the svg rather than a wrapper group.
          const svg = document.querySelector('svg.recharts-surface');
          const ticks = svg
            ? [...svg.querySelectorAll('text.recharts-cartesian-axis-tick-value')]
              .map(t => t.textContent.trim()).filter(Boolean)
            : [];
          const numeric = new Set();
          const axis = ticks.filter(label => {
            if (/^-?\\d+(\\.\\d+)?$/.test(label)) { numeric.add(label); return false; }
            return true;
          });
          return { bars: bars.length, painted: painted.length, axis };
        }""")
        chart_ok = bool(chart) and chart["painted"] > 0 and bool(chart["axis"])
        # A raw id on the axis means the option name was not resolved.
        axis_readable = all(not label.startswith(("scn_", "st_", "q")) for label in chart["axis"]) if chart and chart["axis"] else False
        results.append({"check": "interval chart paints bars", "chart": chart, "pass": chart_ok})
        results.append({"check": "interval chart axis names options, not raw ids", "axis": chart["axis"][:6] if chart else [], "pass": axis_readable})

        results.append({"check": "no page errors", "errors": errors[:10], "pass": not errors})
        await browser.close()

    print(json.dumps(results, indent=2, ensure_ascii=False))
    failed = [item for item in results if not item["pass"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
