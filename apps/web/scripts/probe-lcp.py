"""Measure LCP and initial-load CLS under a slow 4G profile.

The quality bar asks for an LCP under 2.5 seconds on slow 4G. This script
measures it against a throttled connection and fails when the budget is
missed, so the claim is enforced rather than asserted.

The probe uses 1.6 Mbps download, 750 Kbps upload and 150 ms of CDP network
latency, with 4× CPU throttling.

The measurement runs against the production build, because the dev server
serves unbundled modules and would measure the development experience
rather than the shipped one.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

from playwright.async_api import async_playwright

REPO_ROOT = Path(__file__).resolve().parents[3]
BASE = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
REPORT = Path(
    os.getenv("BEBSHAX_QA_LCP", str(REPO_ROOT / "docs-analysis" / "lcp-runs.json"))
)

# Lighthouse's Slow 4G preset. The CDP throughput fields are in bytes per
# second, so a megabit per second has to be multiplied by 1000 and divided
# by 8.
DOWN_BPS = 1.6 * 1000 * 1000 / 8
UP_BPS = 750 * 1000 / 8
LATENCY_MS = 150

LCP_BUDGET_MS = 2500

# Each route is measured more than once and the median is reported.
#
# A single run of this measurement varies by several hundred milliseconds
# between runs, because the machine is busy and the connection setup is not
# under the control of the page. That is wider than the gap between the
# budget and the result on the routes that pass, so a single run cannot tell
# a real regression from a busy machine. The median of several runs is stable
# and is the number the budget is judged on.
#
# Every run starts from an empty cache, so the median is of cold starts.
MEASURE_RUNS = int(os.getenv("BEBSHAX_QA_LCP_RUNS", "5"))

# Lighthouse slows the CPU by four times on top of the network profile. The
# measurement only matches the number Lighthouse reports with the same
# slowdown, so the probe applies it too.
CPU_THROTTLE_RATE = 4

ROUTES = [
    ("landing", "/"),
    ("about", "/about"),
    ("today", "/studies"),
    ("brief", "/runs/run_DemoEN/brief"),
]

# The app screens sit behind a session. In mock mode the role is kept in local
# storage, and a visitor is redirected to the landing page, which would measure
# the landing page under the name of the route. The probe therefore seeds the
# role before the measured navigation.
#
# The seed is written by an init script rather than by loading the app first,
# so the measured page load starts with an empty network cache and the numbers
# match a first visit.
MOCK_ROLE = "founder"
ROLE_SEED = (
    "try { window.localStorage.setItem('bebshax-role', '" + MOCK_ROLE + "'); }"
    " catch (error) {}"
)


async def measure(context, page, path):
    """Return LCP and the largest layout-shift session for one cold load."""
    cdp = await context.new_cdp_session(page)
    await cdp.send("Network.enable")
    # `Network.emulateNetworkConditions` has to be its own call. Passing
    # `networkConditions` inside `Network.enable` is silently ignored, and
    # the measurement then reports an unthrottled page.
    await cdp.send(
        "Network.emulateNetworkConditions",
        {
            "offline": False,
            "latency": LATENCY_MS,
            "downloadThroughput": DOWN_BPS,
            "uploadThroughput": UP_BPS,
            "connectionType": "cellular4g",
        },
    )
    # The cache is emptied rather than switched off.
    #
    # `Network.setCacheDisabled` does more than empty it. It also stops the
    # browser from reusing a resource it has already fetched during the same
    # navigation, which is what a preload is for. With the cache disabled the
    # hero photograph on the landing page was downloaded twice: once by the
    # preload and again by the picture element, and the second request
    # started more than a second later. That is not how a browser behaves on
    # a first visit, so it made the measurement worse than the experience.
    #
    # Clearing the cache before the navigation gives the cold start the
    # measurement wants, and leaves the preload able to do its job.
    await cdp.send("Network.clearBrowserCache")
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate": CPU_THROTTLE_RATE})
    await page.add_init_script(
        """
        window.__lcp = 0;
        window.__cls = 0;
        new PerformanceObserver(list => {
          for (const entry of list.getEntries()) {
            window.__lcp = entry.startTime;
          }
        }).observe({ type: 'largest-contentful-paint', buffered: true });
        let session = 0;
        let first = -Infinity;
        let last = -Infinity;
        new PerformanceObserver(list => {
          for (const entry of list.getEntries()) {
            if (entry.hadRecentInput) continue;
            if (entry.startTime - last >= 1000 || entry.startTime - first >= 5000) {
              first = entry.startTime;
              session = 0;
            }
            last = entry.startTime;
            session += entry.value;
            window.__cls = Math.max(window.__cls, session);
          }
        }).observe({ type: 'layout-shift', buffered: true });
        """
    )
    # The `load` event waits for every image and font, which on slow 4G can
    # take longer than the budget itself. LCP is reported as the page paints,
    # so `domcontentloaded` plus a settle window measures the right thing.
    await page.goto(f"{BASE}{path}", wait_until="domcontentloaded", timeout=60000)
    # LCP keeps updating until the first user interaction, so give the page a
    # moment to settle and to fetch the fonts and images it needs.
    await page.wait_for_timeout(5000)
    lcp, cls = await page.evaluate("[window.__lcp, window.__cls]")
    # A page that reports no largest contentful paint at all did not paint
    # anything the browser would count. That is a real failure, not a fast
    # load, so it is reported rather than averaged into the samples.
    if lcp <= 0:
        html = await page.evaluate(
            "() => ({ title: document.title, nodes: document.querySelectorAll('*').length,"
            " body: (document.body ? document.body.innerText : '').slice(0, 160) })"
        )
        raise RuntimeError(f"no largest contentful paint was reported; {html}")
    # The LCP of a text-only page is the first heading, which paints long
    # before the slow assets arrive. A reading below this floor means the
    # throttle did not apply and the number cannot be trusted.
    throttled = lcp >= 400
    await cdp.detach()
    return lcp, throttled, cls


async def main():
    report = {}
    failures = []
    samples_by_route = {name: [] for name, _ in ROUTES}
    shifts_by_route = {name: [] for name, _ in ROUTES}
    throttled_by_route = {name: True for name, _ in ROUTES}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        # The routes are measured in round-robin order rather than one route
        # after the other.
        #
        # The machine this runs on is not idle, and a busy machine stretches
        # every measurement. Measuring one route five times in a row meant a
        # load spike landed on whichever route happened to be running, and
        # the route measured last carried the whole cost of it. Round-robin
        # spreads any load evenly across the routes, so the comparison
        # between them stays fair and the median stays meaningful.
        #
        # The first round is a warm-up and is discarded. The browser compiles
        # the page's JavaScript on the first visit, and a route measured
        # first would carry that cost while a route measured later would not.
        for round_index in range(MEASURE_RUNS + 1):
            for name, path in ROUTES:
                # A run that fails outright is retried once. A transient
                # failure on a busy machine is not a property of the route,
                # and one dropped sample out of five moves the median.
                error = None
                for _attempt in range(2):
                    context = await browser.new_context(
                        viewport={"width": 390, "height": 844},
                        device_scale_factor=2,
                    )
                    await context.add_init_script(ROLE_SEED)
                    page = await context.new_page()
                    try:
                        lcp, run_throttled, cls = await measure(context, page, path)
                        error = None
                    except Exception as failure:  # noqa: BLE001 - report and keep going
                        lcp = 0
                        run_throttled = False
                        error = failure
                    await context.close()
                    if error is None:
                        break
                if error is not None and round_index > 0:
                    failures.append(f"{name}: {error}")
                if not run_throttled and round_index > 0:
                    failures.append(f"{name}: the slow 4G throttle did not apply")
                if round_index > 0 and lcp > 0:
                    throttled_by_route[name] = throttled_by_route[name] and run_throttled
                    samples_by_route[name].append(lcp)
                    shifts_by_route[name].append(cls)
        for name, _ in ROUTES:
            samples = samples_by_route[name]
            throttled = len(samples) == MEASURE_RUNS and throttled_by_route[name]
            if not samples:
                report[name] = {"samples_ms": [], "cls_samples": [], "pass": False}
                failures.append(f"{name}: no valid samples")
                continue
            # The median of the runs is the number the budget is judged on.
            ordered = sorted(samples)
            shifts = shifts_by_route[name]
            lcp = ordered[len(ordered) // 2]
            ok = 0 < lcp < LCP_BUDGET_MS
            if not ok and lcp:
                failures.append(f"{name}: LCP {lcp:.0f}ms exceeds {LCP_BUDGET_MS}ms")
            report[name] = {
                "lcp_ms": round(lcp),
                "samples_ms": [round(sample) for sample in samples],
                "cls_samples": [round(shift, 5) for shift in shifts],
                "cls_max": round(max(shifts), 5),
                # The best run is the closest this route gets on a machine
                # that is not busy. When the median and the best diverge a
                # lot, the machine was busy during the run and the median is
                # the pessimistic number, not the route's own cost.
                "best_ms": round(ordered[0]),
                "budget_ms": LCP_BUDGET_MS,
                "throttled": throttled,
                "pass": ok and throttled,
            }
            print(
                f"{name:10s} lcp={lcp:7.0f}ms budget={LCP_BUDGET_MS}ms "
                f"throttled={throttled} {'ok' if ok and throttled else 'FAIL'} "
                f"samples={[round(sample) for sample in samples]} best={ordered[0]:.0f}ms "
                f"max_cls={max(shifts):.5f}"
            )
        await browser.close()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote {REPORT}")
    if failures:
        print("LCP failures:")
        for failure in failures:
            print(f"  {failure}")
        sys.exit(1)
    print("LCP budget met on every route.")


if __name__ == "__main__":
    asyncio.run(main())
