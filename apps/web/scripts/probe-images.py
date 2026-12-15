"""Probe the landing page in a real browser: which images loaded, and how wide.

A screenshot can show a black box where an image should be. This prints the
per-image state so the cause is visible instead of guessed.

    python apps/web/scripts/probe-images.py
"""
import asyncio
import os

from playwright.async_api import async_playwright

base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        failed: list[str] = []
        page.on("requestfailed", lambda request: failed.append(f"{request.url} {request.failure}"))
        responses: list[str] = []
        page.on(
            "response",
            lambda response: responses.append(f"{response.status} {response.url}")
            if "/images/" in response.url
            else None,
        )
        await page.goto(f"{base}/?role=visitor&state=dark-en", wait_until="domcontentloaded")
        await page.wait_for_timeout(2500)
        await page.evaluate("document.fonts.ready")

        rows = await page.evaluate(
            """() => [...document.querySelectorAll('.graded-photo')].map(node => {
              const img = node.querySelector('img')
              const r = node.getBoundingClientRect()
              return {
                photo: node.dataset.photo,
                currentSrc: img?.currentSrc ?? null,
                complete: img?.complete ?? null,
                naturalWidth: img?.naturalWidth ?? null,
                naturalHeight: img?.naturalHeight ?? null,
                renderedWidth: Math.round(r.width),
                renderedHeight: Math.round(r.height),
              }
            })"""
        )
        for row in rows:
            print(row)

        print("\nimage responses:")
        for line in responses:
            print(f"  {line}")
        print("\nfailed requests:")
        for line in failed:
            print(f"  {line}")

        await browser.close()


asyncio.run(main())
