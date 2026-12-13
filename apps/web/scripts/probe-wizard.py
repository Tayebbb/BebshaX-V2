"""Wizard end-to-end probe.

Fills the four-step New decision wizard, submits it, and checks that the
analysis starts, the research plan is approved, and the founder lands on the
analysis overview rather than an edit form.
"""

import asyncio
import os
import sys

from playwright.async_api import async_playwright, expect

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173")


async def run_wizard(page, start_path, modal=True):
    await page.goto(f"{BASE}{start_path}", wait_until="domcontentloaded")
    await page.wait_for_selector("main h1", timeout=9000)
    if modal:
        await page.get_by_role("button", name="New decision").first.click()
        scope = page.get_by_role("dialog")
        await expect(scope).to_be_visible()
        shell = scope.locator(".wizard-shell")
    else:
        await page.wait_for_selector("main .wizard-shell", timeout=15000)
        scope = page.locator("main")
        shell = page.locator("main .wizard-shell")
    await expect(shell).to_be_visible()
    await scope.get_by_label("What do you sell?").fill("Mirpur lunch service")
    await scope.get_by_label("Where do you sell it?").fill("Mirpur, Dhaka")
    await scope.get_by_role("button", name="Continue").click()
    await expect(shell).to_have_attribute("data-wizard-step", "2")
    await scope.get_by_label("What choice do you need to make?").fill(
        "Should I open a second lunch counter in Mirpur?"
    )
    await scope.get_by_role("button", name="Continue").click()
    await expect(shell).to_have_attribute("data-wizard-step", "3")
    await scope.get_by_label("Options to compare 1").fill("Second counter in Mirpur")
    await scope.get_by_label("Options to compare 2").fill("Delivery only")
    await scope.get_by_role("button", name="Continue").click()
    await expect(shell).to_have_attribute("data-wizard-step", "4")
    finish = scope.get_by_role("button", name="Create decision")
    print("  finish count:", await finish.count(), "disabled:", await finish.first.is_disabled())
    await finish.click()
    return scope


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        cases = [
            (1200, "/studies?role=founder", True, "modal"),
            (390, "/studies?role=founder", True, "modal"),
            (1200, "/studies/new?role=founder", False, "full page"),
        ]
        for width, start, modal, kind in cases:
            context = await browser.new_context(
                viewport={"width": width, "height": 900}, reduced_motion="reduce"
            )
            page = await context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "console",
                lambda message: (
                    errors.append(f"console:{message.text}") if message.type == "error" else None
                ),
            )
            page.on(
                "response",
                lambda response: (
                    errors.append(f"http {response.status} {response.url}")
                    if "/v1/" in response.url and response.status >= 400
                    else None
                ),
            )
            await run_wizard(page, start, modal)
            # Give the create, approve and navigate a moment to settle.
            await page.wait_for_timeout(3000)
            print(f"{width}w {kind} url={page.url}")
            print("  errors:", errors[:6])
            # The wizard approves the plan itself and lands on the analysis.
            await expect(page.locator("main h1")).to_contain_text(
                "Analysis overview", timeout=30000
            )
            url = page.url
            print(f"{width}w {kind} landed on {url}")
            assert "/edit" not in url, "wizard routed to an edit form"
            assert "/runs/" in url, "wizard did not route to the analysis"
            assert not errors, errors
            await context.close()
        await browser.close()
        print("Wizard approves the research plan and lands on the analysis overview.")


if __name__ == "__main__":
    asyncio.run(main())
