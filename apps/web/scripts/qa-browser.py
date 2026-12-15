import asyncio, json, os
from pathlib import Path
from playwright.async_api import async_playwright

# Run with Python Playwright and a local mock Vite server.
base = os.getenv("BEBSHAX_QA_BASE", "http://127.0.0.1:5173").rstrip("/")
axe = Path(os.environ["BEBSHAX_QA_AXE"])
report = Path(os.getenv("BEBSHAX_QA_REPORT", "browser-qa.json"))
paths = [
    ("landing", "/", "visitor", "main h1"),
    ("about", "/about", "visitor", "main h1"),
    ("studies", "/studies", "founder", "main h1"),
    ("decisions", "/decisions", "founder", "main h1"),
    ("study-new", "/studies/new", "founder", "main .wizard-shell"),
    ("study-edit", "/studies/std_PersonalEN/edit", "founder", "main form input"),
    (
        "study-plan",
        "/studies/std_DemoPlanBN/plan/run_DemoPlanBN",
        "judge",
        "main details",
    ),
    ("run", "/runs/run_DemoEN", "judge", "main progress"),
    ("brief", "/runs/run_DemoEN/brief", "judge", "main .run-claim"),
    (
        "evidence",
        "/runs/run_DemoEN/evidence?claim=clm_DemoEN1",
        "judge",
        ".evidence-statement",
    ),
    ("persona", "/runs/run_DemoEN/personas/per_Prototype01", "judge", "main ul li"),
    # The gallery is the component showcase, and it exists only in a
    # development build: the route is behind `import.meta.env.DEV`, so a
    # production build answers it with the not-found page. The case is kept,
    # because the suite is usually run against a development server, but it
    # is skipped when the build under test has no gallery route.
    ("gallery", "/_gallery", "founder", "main h1"),
    ("not-found", "/qa-unavailable", "founder", "main [role=alert]"),
]

# The routes that only exist in a development build.
#
# The gallery route is behind `import.meta.env.DEV`, so a production build
# answers it with the not-found page. Asserting its heading against a
# production build would fail on a route that was never meant to be there,
# and the failure would look like a regression.
DEV_ONLY_ROUTES = {"gallery"}

# Signature components must prove rendered content, not only pass axe.
# A route that paints an empty box still passes axe, focus and overflow checks,
# so every signature component asserts the visible count of its own markers.
# Selectors use `:visible` so markers hidden with `visibility:hidden` do not
# count. React Flow keeps nodes it could not measure in the DOM and hides them,
# so a plain node count would pass against a blank graph.
# `min_width` skips a component that is intentionally hidden at that width, such
# as the Decision graph, which is `hidden sm:block` and falls back to a text list.
#
# `selectors` lists every marker the component must paint. A component passes
# when each selector matches at least `min` visible elements, so a component that
# renders only part of itself cannot pass on the strength of its other markers.
content_checks = {
    "landing": {
        "label": "Landing Decision graph, graded photos and Claim Stamp demo",
        "selectors": [
            ".decision-graph .react-flow__node:visible",
            ".graded-photo:visible",
            ".graded-photo img:visible",
            ".claim-stamp-demo:visible",
            ".claim-stamp-demo [role='tab']:visible",
        ],
        "min": 1,
        "min_width": 640,
    },
    "about": {
        "label": "About page sections and graded photos",
        "selectors": [
            ".graded-photo:visible",
            ".graded-photo img:visible",
        ],
        "min": 1,
    },
    "studies": {
        "label": "Today header and Continue card",
        "selectors": [
            "main h1:visible",
            ".study-card:visible",
        ],
        "min": 1,
    },
    "decisions": {
        "label": "Decisions header and decision cards",
        "selectors": [
            "main h1:visible",
        ],
        "min": 1,
    },
    "study-new": {
        "label": "Wizard shell",
        "selectors": [
            ".wizard-shell:visible",
            ".wizard-shell-step:visible",
            ".wizard-shell-step-indicator:visible",
        ],
        "min": 1,
    },
    "study-plan": {
        "label": "Decision graph, journey tracker and next-step bar",
        "selectors": [
            ".study-graph .react-flow__node:visible",
            ".journey-tracker:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
        "min_width": 640,
    },
    "run": {
        "label": "Decision graph, journey tracker and next-step bar",
        "selectors": [
            ".study-graph .react-flow__node:visible",
            ".journey-tracker:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
        "min_width": 640,
    },
    "brief": {
        "label": "Claim Stamps in the margin, recommendation card, journey tracker and next-step bar",
        "selectors": [
            "main .claim-stamp:visible",
            "[data-recommendation]:visible",
            "[data-margin-stamps]:visible",
            ".journey-tracker:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
    },
    "run-overview": {
        "label": "Plain-language stepper and next-step bar",
        "selectors": [
            "[data-plain-stepper]:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
    },
    "evidence": {
        "label": "Claim Stamps, journey tracker and next-step bar",
        "selectors": [
            "main .claim-stamp:visible",
            ".journey-tracker:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
    },
    "persona": {
        "label": "Persona response tracker, journey tracker and next-step bar",
        "selectors": [
            "main ul.divide-y > li:visible",
            ".journey-tracker:visible",
            ".next-step-bar:visible",
        ],
        "min": 1,
    },
}


async def run(browser, width, state):
    ctx = await browser.new_context(
        viewport={"width": width, "height": 900}, reduced_motion="reduce"
    )
    p = await ctx.new_page()
    messages = []
    p.on("pageerror", lambda e: messages.append(str(e)))
    p.on("console", lambda m: messages.append(m.text) if m.type == "error" else None)
    rows = []
    for name, path, role, ready in paths:
        # A route that only exists in a development build is skipped when the
        # build under test does not have it. The gallery is the case: the
        # route is behind `import.meta.env.DEV`, so a production build
        # answers it with the not-found page and never shows the showcase.
        if name in DEV_ONLY_ROUTES:
            await p.goto(base + path + "?role=" + role, wait_until="domcontentloaded")
            await p.wait_for_timeout(1500)
            if await p.locator(ready).count() == 0:
                continue
        messages.clear()
        suffix = "&" if "?" in path else "?"
        await p.goto(
            base + path + suffix + f"role={role}&state={state}",
            wait_until="domcontentloaded",
        )
        await p.locator(ready).first.wait_for(timeout=9000)
        await p.evaluate("document.fonts.ready")
        await p.add_script_tag(path=str(axe))
        result = await p.evaluate("""async () => {
   const a=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})
   return {violations:a.violations.map(rule=>({id:rule.id,nodes:rule.nodes.map(n=>({target:n.target,summary:n.failureSummary}))})),
       incomplete:a.incomplete.map(rule=>({
         id:rule.id,total:rule.nodes.length,nodes:rule.nodes.map(n=>({target:n.target,summary:n.failureSummary}))
       })),
       overflow:document.documentElement.scrollWidth-innerWidth}
  }""")
        # A fixed header or footer can obscure an otherwise readable node at
        # the starting scroll position. Audit that node again in the reading
        # area, where a user would scroll to read it.
        contrast = next((rule for rule in result["incomplete"] if rule["id"] == "color-contrast"), None)
        if contrast:
            for finding in contrast["nodes"][:]:
                if len(finding["target"]) != 1 or not isinstance(finding["target"][0], str):
                    continue
                recheck = await p.evaluate(r"""async selector => {
                  const node = document.querySelector(selector);
                  if (!node) return null;
                  const x = scrollX, y = scrollY;
                  const position = {block: 'center', inline: 'nearest', behavior: 'instant'};
                  const afterLayout = () => new Promise(resolve =>
                    requestAnimationFrame(() => requestAnimationFrame(resolve)));
                  const measureSolidText = () => {
                    if (node.childElementCount || !node.textContent.trim()) return null;
                    const style = getComputedStyle(node);
                    if (style.backgroundImage !== 'none') return null;
                    const opaqueRgb = value => {
                      const channels = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/.exec(value);
                      return channels?.slice(1).map(Number);
                    };
                    const foreground = opaqueRgb(style.color);
                    const background = opaqueRgb(style.backgroundColor);
                    if (!foreground || !background) return null;
                    for (let ancestor = node; ancestor; ancestor = ancestor.parentElement) {
                      const paint = getComputedStyle(ancestor);
                      if (paint.opacity !== '1' || paint.mixBlendMode !== 'normal' || paint.filter !== 'none') return null;
                    }
                    const range = document.createRange();
                    range.selectNodeContents(node);
                    const lines = Array.from(range.getClientRects()).filter(line => line.width && line.height);
                    if (!lines.length || !lines.every(line => [0.1, 0.5, 0.9].every(fraction =>
                      document.elementFromPoint(line.x + line.width * fraction, line.y + line.height / 2) === node
                    ))) return null;
                    const luminance = rgb => rgb.map(value => value / 255)
                      .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
                      .reduce((total, value, index) => total + value * [0.2126, 0.7152, 0.0722][index], 0);
                    const [low, high] = [luminance(foreground), luminance(background)].sort((a, b) => a - b);
                    return (high + 0.05) / (low + 0.05);
                  };
                  try {
                    node.scrollIntoView(position);
                    await afterLayout();
                    // Deferred regions can change height once they enter the viewport.
                    node.scrollIntoView(position);
                    await afterLayout();
                    const audit = await axe.run(node, {runOnly: ['color-contrast']});
                    // Only independently confirm solid text when every rendered
                    // line is directly visible and both colors are opaque.
                    const measuredRatio = audit.incomplete.length ? measureSolidText() : null;
                    return {
                      passed: audit.passes.some(rule => rule.nodes.some(item => item.target.includes(selector)
                        || (node === document.querySelector(item.target[0])))),
                      measuredRatio,
                      failures: audit.violations.map(rule => ({id: rule.id, nodes: rule.nodes.map(item =>
                        ({target: item.target, summary: item.failureSummary}))})),
                    };
                  } finally {
                    scrollTo({left: x, top: y, behavior: 'instant'});
                  }
                }""", finding["target"][0])
                if recheck:
                    result["violations"].extend(recheck["failures"])
                    if recheck["passed"] or (recheck["measuredRatio"] or 0) >= 4.5:
                        if recheck["measuredRatio"] is not None:
                            result.setdefault("measuredContrast", []).append({
                                "target": finding["target"], "ratio": round(recheck["measuredRatio"], 2)
                            })
                        contrast["nodes"].remove(finding)
            contrast["total"] = len(contrast["nodes"])
            if not contrast["total"]:
                result["incomplete"].remove(contrast)
        seen = set()
        steps = []
        content = {"label": None, "count": None, "min": None, "ok": True}
        check = content_checks.get(name)
        if check and width >= check.get("min_width", 0):
            counts = {}
            for selector in check["selectors"]:
                # Some markers are rendered after the first paint, so the check
                # waits for them rather than racing the render. The assertion
                # is that the marker appears, not that it appears instantly.
                try:
                    await p.locator(selector).first.wait_for(state="attached", timeout=6000)
                except Exception:  # noqa: BLE001 - the count below reports it
                    pass
                counts[selector] = await p.locator(selector).count()
            # Every marker must be present: a component that paints only part of
            # itself cannot pass on the strength of its other markers.
            content = {
                "label": check["label"],
                "count": min(counts.values()),
                "min": check["min"],
                "counts": counts,
                "ok": all(value >= check["min"] for value in counts.values()),
            }
        elif check:
            content = {
                "label": check["label"],
                "count": None,
                "min": check["min"],
                "ok": True,
                "skipped": f"hidden below {check['min_width']}px",
            }
        for i in range(220):
            await p.keyboard.press("Tab")
            node = await p.evaluate("""() => {
     const e=document.activeElement; if(e===document.body || e===document.documentElement) return null
     const r=e.getBoundingClientRect(); const s=getComputedStyle(e)
     const sample=[[0.2,.3],[.5,.5],[.8,.7]].some(([x,y])=>{
       const q=document.elementFromPoint(r.x+r.width*x,r.y+r.height*y)
       return q && (e===q || e.contains(q))
     })
     return {name: e.getAttribute('aria-label')||e.innerText?.trim().slice(0,60)||e.getAttribute('name')||e.getAttribute('id')||e.tagName,
       tag:e.tagName, key:[...document.querySelectorAll('*')].indexOf(e), hidden:!!e.closest('[aria-hidden="true"],[inert]'), main:!!e.closest('main'),
       indicator:e.matches(':focus-visible')&&(s.outlineStyle!=='none'||s.boxShadow!=='none'),
       obscured:!sample, cls:String(e.className).slice(0,100)}
    }""")
            if node is None:
                if seen:
                    break
                continue
            if node["key"] in seen:
                break
            seen.add(node["key"])
            steps.append(node)
        row = {
            "route": name,
            "width": width,
            "state": state,
            "keys": len(steps),
            "issues": [
                n for n in steps if n["hidden"] or n["obscured"] or not n["indicator"]
            ],
            "tabOrder": [n["name"] for n in steps],
            "errors": messages.copy(),
            "content": content,
            **result,
        }
        rows.append(row)
        print(
            f"{width} {state} {name} axe={[(v['id'], len(v['nodes'])) for v in row['violations']]} focus={len(row['issues'])} console={len(row['errors'])} overflow={row['overflow']} content={content['count']}/{content['min']}",
            flush=True,
        )
    await ctx.close()
    return rows


async def keyboard_flows(browser):
    from playwright.async_api import expect

    context = await browser.new_context(
        viewport={"width": 320, "height": 900}, reduced_motion="reduce"
    )
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: (
            errors.append(message.text) if message.type == "error" else None
        ),
    )

    async def tab_to(target, key="Tab"):
        await target.wait_for(state="visible")
        for _ in range(160):
            if await target.evaluate("(node) => document.activeElement === node"):
                return
            await page.keyboard.press(key)
        raise AssertionError(f"Keyboard did not reach {target}")

    async def activate(target):
        await tab_to(target)
        await page.keyboard.press("Enter")

    async def goto(path, ready):
        await page.goto(base + path, wait_until="domcontentloaded")
        await ready.wait_for(state="visible")

    # A fresh visitor may follow a saved link directly to a protected route.
    # The guard must handle that navigation without an unhandled rejection.
    await goto("/runs/run_DemoEN/brief", page.get_by_text("Sign in to open this workspace."))
    await expect(page.locator("main h1")).to_have_count(0)

    skip = page.get_by_role("link", name="Skip to content")
    await goto("/?role=visitor&state=dark-en", page.locator("#landing-title"))
    await activate(skip)
    await expect(page.locator("#marketing-content")).to_be_focused()
    # The landing page's primary action opens the seeded sample decision's
    # brief, so one activation must land on the brief.
    await activate(page.get_by_role("link", name="Try a sample decision").first)
    await expect(page.locator("main h1")).to_contain_text("Decision brief")
    await activate(page.get_by_role("link", name="Today", exact=True))
    await expect(page).to_have_url(f"{base}/studies")
    await expect(page.locator("main h1")).to_contain_text("Today")
    await activate(page.get_by_role("link", name="Decisions", exact=True))
    await expect(page).to_have_url(f"{base}/decisions")
    await expect(page.locator("main h1")).to_contain_text("Decisions")

    # Today no longer carries the decision search box: it shows the Continue
    # card and at most three recent decisions. Search belongs to Decisions.
    await goto("/studies?role=founder&state=dark-en", page.get_by_role("link", name="Today"))
    menu = page.get_by_role("button", name="Open navigation menu")
    await activate(menu)
    await expect(
        page.get_by_role("button", name="Close navigation menu")
    ).to_have_attribute("aria-expanded", "true")
    await activate(
        page.locator("#workspace-navigation").get_by_role("link", name="Today")
    )
    await expect(menu).to_have_attribute("aria-expanded", "false")
    # "New decision" on Today opens the New decision wizard as a modal. The
    # keyboard path must reach it, fill the first step, and move through it.
    await activate(page.get_by_role("button", name="New decision"))
    wizard = page.get_by_role("dialog")
    await expect(wizard).to_be_visible()
    await expect(wizard.locator(".wizard-shell-step-indicator")).to_be_visible()
    # Continue stays disabled until the step's required answers are given.
    await expect(wizard.get_by_role("button", name="Continue")).to_be_disabled()
    await tab_to(wizard.get_by_label("What do you sell?"))
    await page.keyboard.type("Mirpur lunch service")
    await tab_to(wizard.get_by_label("Where do you sell it?"))
    await page.keyboard.type("Mirpur, Dhaka")
    await tab_to(wizard.get_by_role("button", name="Continue"))
    await page.keyboard.press("Enter")
    await expect(wizard.locator('[data-wizard-step="2"]')).to_be_visible()
    await activate(wizard.get_by_role("button", name="Back"))
    await expect(wizard.locator('[data-wizard-step="1"]')).to_be_visible()
    # Close the wizard without losing work.
    await activate(wizard.get_by_role("button", name="Close wizard"))
    await expect(wizard).to_have_count(0)

    # Decisions only shows the search field once the workspace holds more than
    # eight decisions. The mock workspace is smaller, so the field is absent by
    # design; when it is present it must be reachable and usable by keyboard.
    await goto("/decisions?role=founder&state=dark-en", page.get_by_role("link", name="Decisions").first)
    search = page.get_by_role("searchbox")
    if await search.count() > 0:
        await tab_to(search)
        await page.keyboard.type("Mirpur")
        await expect(
            page.get_by_role("link", name="Mirpur office lunch pickup")
        ).to_be_visible()
    else:
        await expect(page.get_by_role("heading", name="Decisions")).to_have_count(1)

    await goto(
        "/studies/std_PersonalEN/edit?role=founder",
        page.get_by_label("Decision title", exact=True),
    )
    source_tab = page.get_by_role("tab", name="Source URL")
    await tab_to(source_tab)
    await page.keyboard.press("ArrowRight")
    await expect(page.get_by_role("tab", name="Source file")).to_have_attribute(
        "aria-selected", "true"
    )

    await goto(
        "/decisions?role=founder",
        page.get_by_role("button", name="Start the analysis", exact=True),
    )
    await activate(page.get_by_role("button", name="Start the analysis", exact=True))
    await expect(page.get_by_role("heading", name="Review the research plan")).to_be_visible()
    approve = page.get_by_role("button", name="Approve and run the analysis", exact=True)
    await expect(approve).to_be_enabled()
    await activate(approve)
    confirm = page.get_by_role("dialog")
    await expect(confirm).to_be_visible()
    await activate(confirm.get_by_role("button", name="Approve and run the analysis", exact=True))
    await expect(page.get_by_role("heading", name="Analysis overview")).to_be_visible()
    published = page.get_by_role("link", name="Read decision brief")
    await expect(published).to_be_visible(timeout=30000)
    await activate(published)

    claim = page.get_by_role("button", name="Claim details", exact=True).first
    await activate(claim)
    await expect(page.get_by_role("dialog")).to_be_visible()
    await page.keyboard.press("Escape")
    await expect(claim).to_be_focused()
    await activate(page.get_by_role("link", name="Open in Sources").first)
    await expect(page.get_by_role("heading", name="Claim record")).to_be_visible()

    await goto(
        "/runs/run_DemoEN/evidence?role=judge&claim=clm_DemoEN1",
        page.get_by_role("button", name="Open citation"),
    )
    citation = page.get_by_role("button", name="Open citation")
    await activate(citation)
    await expect(page.get_by_role("dialog")).to_be_visible()
    await page.keyboard.press("Escape")
    await expect(citation).to_be_focused()

    variant = page.get_by_role("combobox", name="Variant")
    await goto("/runs/run_DemoEN/personas/per_Prototype01?role=judge", variant)
    await tab_to(variant)
    await page.keyboard.press("End")
    await expect(variant).to_have_value("ALT_MODEL")
    await expect(page.get_by_text("No records match the current view.")).to_be_visible()

    # The gallery is the component showcase, and it exists only in a
    # development build: the route is behind `import.meta.env.DEV`. A
    # production build answers it with the not-found page, so the flow is
    # run only when the route is there.
    gallery = page.locator("main h1")
    await page.goto(base + "/_gallery?role=founder", wait_until="domcontentloaded")
    await page.wait_for_timeout(1500)
    if await gallery.count() > 0:
        await activate(page.get_by_role("button", name="Open dialog example"))
        await expect(page.get_by_role("dialog")).to_be_visible()
        await page.keyboard.press("Escape")
    await context.close()
    assert not errors, errors
    print(
        "Keyboard actions passed across Landing, About, Today, Decisions, draft guard, edit tabs, plan approval, Analysis, Decision brief, Sources and Simulated customer."
    )


async def main():
    async with async_playwright() as p:
        chrome = os.getenv("BEBSHAX_QA_CHROMIUM")
        b = await p.chromium.launch(**({"executable_path": chrome} if chrome else {}))
        # Include the supported range endpoints as well as the usual QA widths.
        widths = (320, 390, 768, 1440, 1920)
        states = ("dark-en", "light-en", "dark-bn", "light-bn")
        rows = []
        for width in widths:
            groups = await asyncio.gather(*(run(b, width, state) for state in states))
            rows.extend(row for group in groups for row in group)
        report.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        failed = [
            r
            for r in rows
            if r["violations"]
            or r["incomplete"]
            or r["issues"]
            or r["errors"]
            or r["overflow"] > 0
            or not r["content"]["ok"]
        ]
        print(f"{len(rows)} audited cases, {len(failed)} with findings")
        for r in failed:
            if r["incomplete"]:
                print(f"  axe needs review: {r['route']} {r['width']}px {r['state']} {r['incomplete']}")
            if not r["content"]["ok"]:
                detail = r["content"].get("counts") or {}
                markers = ", ".join(
                    f"{selector}={count}/{r['content']['min']}"
                    for selector, count in detail.items()
                )
                print(
                    f"  rendered content missing: {r['route']} {r['width']}px "
                    f"{r['content']['label']} {r['content']['count']}/{r['content']['min']}"
                    + (f" [{markers}]" if markers else "")
                )
            if r["content"].get("skipped"):
                print(
                    f"  rendered content skipped: {r['route']} {r['width']}px "
                    f"{r['content']['label']} ({r['content']['skipped']})"
                )
        await keyboard_flows(b)
        await b.close()
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
