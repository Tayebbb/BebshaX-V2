"""Rendered-content check for the React Flow graphs.

The Phase 10 audit only ran axe, focus and overflow checks, so a graph whose
nodes never got measured (every node painted with `visibility: hidden`) passed
the audit while rendering as an empty box. This script asserts that the nodes
are actually visible on screen.

Run with Python Playwright against a local mock Vite server:

    $env:BEBSHAX_QA_BASE='http://127.0.0.1:5173'
    python apps/web/scripts/qa-graph.py
"""
import asyncio
import os
import sys
from pathlib import Path

from playwright.async_api import async_playwright

base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
REPO_ROOT = Path(__file__).resolve().parents[3]
shots = Path(
    os.getenv("BEBSHAX_QA_SHOTS", str(REPO_ROOT / "handoffs/screens/graph"))
).resolve()
widths = (768, 1200, 1440)

# name, path, role, expected visible node count, graph container selector
graphs = [
    ("run-decision-graph", "/runs/run_DemoEN", "judge", 7, ".study-graph"),
    ("plan-graph", "/studies/std_DemoEN/plan/run_DemoEN", "founder", 4, ".study-graph"),
    ("landing-decision-graph", "/", "visitor", 5, ".decision-graph"),
]


async def check_graph(page, name, path, role, expected, container, width):
    await page.set_viewport_size({"width": width, "height": 900})
    await page.goto(
        f"{base}{path}?role={role}&lang=en", wait_until="domcontentloaded"
    )
    await page.locator(container).first.wait_for(timeout=9000)
    await page.wait_for_timeout(1200)

    # `:visible` is the assertion that matters: React Flow hides nodes it could
    # not measure, so a plain node count would pass on a blank graph.
    visible = page.locator(f"{container} .react-flow__node:visible")
    count = await visible.count()
    labels = [text.strip() for text in await visible.all_inner_texts()]
    edges = await page.locator(f"{container} .react-flow__edge").count()

    shots.mkdir(parents=True, exist_ok=True)
    shot = shots / f"{name}-{width}.png"
    await page.locator(container).first.screenshot(path=str(shot))

    ok = count == expected
    print(
        f"{'PASS' if ok else 'FAIL'} {name} {width}px "
        f"visible_nodes={count}/{expected} edges={edges} labels={labels}"
    )
    if not ok:
        print(f"  screenshot: {shot}")
    return ok, count, expected, shot


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(reduced_motion="reduce")
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "console",
            lambda m: errors.append(m.text) if m.type == "error" else None,
        )

        failures = []
        results = []
        for name, path, role, expected, container in graphs:
            for width in widths:
                ok, count, expected_count, shot = await check_graph(
                    page, name, path, role, expected, container, width
                )
                results.append((name, width, count, expected_count, str(shot)))
                if not ok:
                    failures.append(f"{name}@{width}px: {count}/{expected_count}")

        await context.close()
        await browser.close()

        print()
        for name, width, count, expected_count, shot in results:
            print(f"  {name} {width}px -> {count}/{expected_count} ({shot})")
        if errors:
            failures.extend(f"console/page errors: {errors}")
        if failures:
            print("\nFAILED:")
            for failure in failures:
                print(f"  {failure}")
            raise SystemExit(1)
        print(
            f"\nGraph rendering passed: {len(results)} cases, "
            f"{len(results)} visible node counts matched at {', '.join(str(w) + 'px' for w in widths)}."
        )


if __name__ == "__main__":
    asyncio.run(main())
