"""Open the collapsed interval section on the brief and confirm the chart paints."""

import asyncio
import os

from playwright.async_api import async_playwright

# The server under test. The probes run against the production build, which
# the static server serves on its own port, so the address comes from the
# environment rather than being written down here.
BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
        )
        page = await context.new_page()
        await page.goto(f"{BASE}/runs/run_DemoEN/brief?role=judge", wait_until="domcontentloaded")
        await page.wait_for_selector("main h1", timeout=15000)
        await page.evaluate("document.fonts.ready")
        await page.wait_for_timeout(1500)

        before = await page.evaluate(
            """() => {
              const el = document.querySelector('.recharts-responsive-container')
              if (!el) return null
              const r = el.getBoundingClientRect()
              return { bars: document.querySelectorAll('.recharts-bar-rectangle').length,
                       open: !!el.closest('details[open]'),
                       visible: r.width > 0 && r.height > 0 }
            }"""
        )
        print("before open:", before)

        await page.locator("summary", has_text="Simulated panel intervals").first.click()
        await page.wait_for_timeout(1500)

        after = await page.evaluate(
            """() => {
              const el = document.querySelector('.recharts-responsive-container')
              const r = el.getBoundingClientRect()
              const bars = [...document.querySelectorAll('.recharts-bar-rectangle')]
              const painted = bars.filter(b => {
                const br = b.getBoundingClientRect()
                return br.width > 0 && br.height > 0
              })
              const ticks = [...document.querySelectorAll('.recharts-yAxis .recharts-cartesian-axis-tick-value')]
              const allTicks = [...document.querySelectorAll('.recharts-cartesian-axis-tick-value')]
              const yTickText = [...document.querySelectorAll('.recharts-yAxis text')]
              const xTickText = [...document.querySelectorAll('.recharts-xAxis text')]
              return {
                open: !!el.closest('details[open]'),
                bars: bars.length,
                paintedBars: painted.length,
                axisTicks: ticks.length,
                allTicks: allTicks.length,
                yAxisTexts: yTickText.map(t => t.textContent).slice(0, 6),
                xAxisTexts: xTickText.map(t => t.textContent).slice(0, 6),
                yAxisPresent: !!document.querySelector('.recharts-yAxis'),
                labels: ticks.map(t => t.textContent).slice(0, 4),
                rows: document.querySelectorAll('[data-numeric="true"]').length,
              }
            }"""
        )
        print("after open:", after)

        await page.evaluate(
            """() => {
              const el = document.querySelector('.recharts-responsive-container')
              if (el) el.scrollIntoView({ block: 'center' })
            }"""
        )
        await page.wait_for_timeout(800)
        await page.screenshot(
            path="e:/Bebsha/handoffs/screens/stage5/chart-region.png", full_page=False
        )
        await browser.close()


asyncio.run(main())
