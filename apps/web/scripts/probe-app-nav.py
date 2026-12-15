#!/usr/bin/env python3
"""Probe the Stage 4 app navigation and the sample-decision reachability.

Checks, against a running dev server:
  * the landing nav has at most four anchors plus the language toggle, Log in
    and one pill CTA;
  * the app nav is exactly Today, Decisions, How it works, plus "New decision";
  * the mobile bottom tab bar carries the same destinations;
  * the sample decision is reachable from the landing page within two clicks
    and lands on its brief;
  * no visible control is still labelled with the old vocabulary.

Run:  python apps/web/scripts/probe-app-nav.py
"""

import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")

OLD_VOCABULARY = [
    "new study",
    "new research plan",
    "studies",
    "runs",
    "evidence ledger",
    "synthetic persona",
    "scenarios",
    "create research plan",
    "approve plan",
    "open run",
    "loading run",
    "cancel run",
    "plan version",
    "research plan approved",
    "run overview",
    "run timeline",
    "run seed",
    "run completed",
    "all run statuses",
    "no run yet",
    "view studies",
    "decision study",
    "study title",
    "study summary",
    "untitled study",
    "save study",
    "edit study",
    "delete study",
    "open in evidence",
    "brief published",
    "start a new run",
    "loading run",
]


def visible_texts(page):
    return page.eval_on_selector_all(
        "body a, body button, body [role=tab], body h1, body h2, body h3, body label",
        "els => els.filter(e => e.offsetParent !== null || getComputedStyle(e).position === 'fixed')"
        ".map(e => (e.textContent || '').trim())",
    )


async def main() -> int:
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # --- Landing nav -------------------------------------------------
        await page.goto(f"{BASE}/", wait_until="networkidle")
        nav_links = await page.eval_on_selector_all(
            "header nav a[href*='#']",
            "els => els.map(e => e.textContent.trim())",
        )
        has_lang = await page.locator("header button[aria-label*='anguage']").count()
        has_signin = await page.get_by_text("Log in", exact=True).count()
        cta = await page.locator("header a.study-primary").count()
        results.append({
            "check": "landing nav anchors <= 4",
            "anchors": nav_links,
            "count": len(nav_links),
            "pass": len(nav_links) <= 4,
        })
        results.append({
            "check": "landing nav has language toggle",
            "count": has_lang,
            "pass": has_lang > 0,
        })
        results.append({
            "check": "landing nav has Log in",
            "count": has_signin,
            "pass": has_signin > 0,
        })
        results.append({
            "check": "landing nav has exactly one pill CTA",
            "count": cta,
            "pass": cta == 1,
        })

        # --- Sample decision reachable within 2 clicks --------------------
        await page.goto(f"{BASE}/", wait_until="networkidle")
        first = page.locator("main a.study-primary").first
        first_label = (await first.text_content() or "").strip()
        await first.click()
        await page.wait_for_url("**/runs/**", timeout=15000)
        after_one = page.url
        landed_on_brief = "/brief" in after_one
        results.append({
            "check": "sample decision one click from landing, lands on its brief",
            "cta": first_label,
            "url": after_one,
            "pass": landed_on_brief,
        })

        # --- App nav ------------------------------------------------------
        await page.goto(f"{BASE}/studies?role=founder&state=dark-en", wait_until="networkidle")
        await page.wait_for_timeout(600)
        app_links = await page.eval_on_selector_all(
            "aside nav a[href='/studies'], aside nav a[href='/decisions'], aside nav a[href='/about']",
            "els => els.map(e => e.textContent.trim())",
        )
        new_decision = await page.locator("aside a[href='/studies/new']").count()
        results.append({
            "check": "app nav is exactly Today, Decisions, How it works",
            "links": app_links,
            "pass": app_links == ["Today", "Decisions", "How it works"],
        })
        results.append({
            "check": "app nav has a New decision action",
            "count": new_decision,
            "pass": new_decision > 0,
        })

        # --- Mobile bottom tab bar ----------------------------------------
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.goto(f"{BASE}/studies?role=founder&state=dark-en", wait_until="networkidle")
        await page.wait_for_timeout(600)
        tab_bar_visible = await page.locator(".app-tab-bar").is_visible()
        tab_links = await page.eval_on_selector_all(
            ".app-tab-bar a",
            "els => els.map(e => (e.textContent || '').trim())",
        )
        tab_new = await page.locator(".app-tab-bar a[href='/studies/new']").count()
        results.append({
            "check": "mobile bottom tab bar is visible",
            "visible": tab_bar_visible,
            "pass": tab_bar_visible,
        })
        results.append({
            "check": "mobile bottom tab bar carries Today, Decisions, How it works",
            "links": tab_links,
            "pass": set(tab_links) >= {"Today", "Decisions", "How it works"},
        })
        results.append({
            "check": "mobile bottom tab bar has a New decision button",
            "count": tab_new,
            "pass": tab_new > 0,
        })

        # --- Old vocabulary on the rendered pages --------------------------
        await page.set_viewport_size({"width": 1440, "height": 900})
        offences = []
        for path in ("/", "/about", "/studies?role=founder&state=dark-en", "/decisions?role=founder&state=dark-en",
                     "/studies/new?role=founder&state=dark-en", "/runs/run_DemoEN/brief?role=judge&state=dark-en"):
            await page.goto(f"{BASE}{path}", wait_until="networkidle")
            await page.wait_for_timeout(400)
            for text in await visible_texts(page):
                lowered = text.lower()
                for word in OLD_VOCABULARY:
                    if word in lowered:
                        offences.append({"path": path, "text": text[:120], "word": word})
        results.append({
            "check": "no old vocabulary in visible labels",
            "offences": offences[:20],
            "count": len(offences),
            "pass": not offences,
        })

        results.append({
            "check": "no page errors",
            "errors": errors[:10],
            "pass": not errors,
        })
        await browser.close()

    print(json.dumps(results, indent=2, ensure_ascii=False))
    failed = [item for item in results if not item["pass"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
