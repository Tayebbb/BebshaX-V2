"""Check that the Bangla strings actually render on screen.

The i18n checker proves the two tables agree. This proves the Bangla table is
reached: the page is loaded in Bangla, the text is read back, and every
expected Bangla string is looked for. A page that silently fell back to
English would fail here.

    python apps/web/scripts/probe-bangla.py
"""

from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BEBSHAX_QA_BASE", "http://127.0.0.1:4173")

# The route, the role it needs, and the Bangla strings that must be visible.
ROUTES: dict[str, tuple[str, tuple[str, ...]]] = {
    "/": (
        "visitor",
        (
            "সিদ্ধান্ত",  # a decision
            "একটি নমুনা সিদ্ধান্ত দেখুন",  # try a sample decision
            "প্রোটোটাইপ ডেটা",  # prototype data
        ),
    ),
    "/about": (
        "visitor",
        (
            "কীভাবে পড়বেন",  # how to read
            "চারটি স্ট্যাম্প",  # four stamps
            "সিন্থেটিক",  # synthetic
            "অনুমান",  # assumption
            "সতর্কতা",  # alarm
            "উৎস",  # sources
        ),
    ),
    "/studies": (
        "founder",
        (
            "আজ",  # today
            "সিদ্ধান্ত",  # decisions
            "নতুন সিদ্ধান্ত",  # new decision
            "কীভাবে কাজ করে",  # how it works
        ),
    ),
    "/decisions": (
        "founder",
        (
            "সিদ্ধান্ত",  # decisions
        ),
    ),
    "/runs/run_DemoEN/brief": (
        "founder",
        (
            "সিদ্ধান্ত",  # decisions
        ),
    ),
}

# English chrome strings that must never appear while the page is in Bangla.
#
# The check is scoped to the navigation and the skip link, not the whole
# document. Seeded content keeps one canonical language — a source excerpt or a
# fixture disclaimer is data, not chrome — but a nav label is written by this
# app and must follow the reader's language.
FORBIDDEN = ("How it works", "New decision", "Skip to content")

# Where to look for the chrome.
CHROME = "#workspace-navigation, header nav, .app-tab-bar, a[href='#main']"


def main() -> None:
    failures: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for route, (role, expected) in ROUTES.items():
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors: list[str] = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"{BASE}{route}?lang=bn&role={role}", wait_until="domcontentloaded")
            page.wait_for_timeout(2500)
            body = page.inner_text("body")

            for needle in expected:
                if needle not in body:
                    failures.append(f"{route}: missing Bangla text {needle!r}")

            for needle in FORBIDDEN:
                if needle in body:
                    # The chrome must be Bangla. The seeded content around it
                    # may carry an English fixture disclaimer, which is data.
                    chrome = page.locator(CHROME)
                    if chrome.count() and needle in chrome.first.inner_text():
                        failures.append(f"{route}: English chrome fallback {needle!r}")

            chrome = page.locator(CHROME)
            if chrome.count():
                chrome_text = chrome.first.inner_text()
                if not any("আ" <= ch <= "৿" for ch in chrome_text):
                    failures.append(f"{route}: chrome is not Bangla: {chrome_text[:80]!r}")

            if errors:
                failures.append(f"{route}: page errors {errors}")

            print(f"{route:<30} role={role:<8} checked={len(expected)} errors={len(errors)}")
            page.close()
        browser.close()

    if failures:
        print("\nFAILURES:")
        for failure in failures:
            print(f"  {failure}")
        raise SystemExit(1)
    print("\nBangla renders on every surface")


if __name__ == "__main__":
    sys.exit(main())
