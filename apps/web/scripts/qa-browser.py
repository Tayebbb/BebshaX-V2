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
    ("studies", "/studies", "founder", "main ul[aria-label] li"),
    ("study-new", "/studies/new", "founder", "main form input"),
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
    ("gallery", "/_gallery", "founder", "main h1"),
    ("not-found", "/qa-unavailable", "founder", "main [role=alert]"),
]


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
       incomplete:a.incomplete.map(rule=>({id:rule.id,total:rule.nodes.length})),
       overflow:document.documentElement.scrollWidth-innerWidth}
  }""")
        seen = set()
        steps = []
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
            **result,
        }
        rows.append(row)
        print(
            f"{width} {state} {name} axe={[(v['id'], len(v['nodes'])) for v in row['violations']]} focus={len(row['issues'])} console={len(row['errors'])} overflow={row['overflow']}",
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

    skip = page.get_by_role("link", name="Skip to content")
    await goto("/?role=visitor&state=dark-en", page.locator("#landing-title"))
    await activate(skip)
    await expect(page.locator("#marketing-content")).to_be_focused()
    await activate(page.locator("main .study-primary"))
    await expect(page.locator("main h1")).to_contain_text("How to read")
    await activate(page.locator("main .study-primary"))
    await expect(page.locator("#landing-title")).to_be_visible()

    await goto("/studies?role=founder&state=dark-en", page.get_by_role("searchbox"))
    menu = page.get_by_role("button", name="Open navigation menu")
    await activate(menu)
    await expect(
        page.get_by_role("button", name="Close navigation menu")
    ).to_have_attribute("aria-expanded", "true")
    await activate(
        page.locator("#workspace-navigation").get_by_role("link", name="Studies")
    )
    await expect(menu).to_have_attribute("aria-expanded", "false")
    await tab_to(page.get_by_role("searchbox"))
    await page.keyboard.type("Mirpur")
    await expect(
        page.get_by_role("link", name="Mirpur office lunch pickup")
    ).to_be_visible()
    await activate(page.get_by_role("link", name="New study"))

    title = page.get_by_label("Study title", exact=True)
    await tab_to(title)
    await page.keyboard.type("Keyboard draft")
    await tab_to(
        page.get_by_role("link", name="Back to studies", exact=True), "Shift+Tab"
    )
    await page.keyboard.press("Enter")
    guard = page.get_by_role("alertdialog")
    await expect(guard).to_be_visible()
    await page.keyboard.press("Escape")
    await expect(guard).to_have_count(0)
    await expect(title).to_have_value("Keyboard draft")
    # Reload only after clearing the draft, so the document guard is exercised by the initial link.
    await tab_to(title)
    await page.keyboard.press("Control+A")
    await page.keyboard.press("Backspace")

    await goto(
        "/studies/std_PersonalEN/edit?role=founder",
        page.get_by_label("Study title", exact=True),
    )
    source_tab = page.get_by_role("tab", name="Source URL")
    await tab_to(source_tab)
    await page.keyboard.press("ArrowRight")
    await expect(page.get_by_role("tab", name="Source file")).to_have_attribute(
        "aria-selected", "true"
    )

    await goto(
        "/studies?role=founder",
        page.get_by_role("button", name="Create plan", exact=True),
    )
    await activate(page.get_by_role("button", name="Create plan", exact=True))
    await expect(page.get_by_role("heading", name="Review plan")).to_be_visible()
    approve = page.get_by_role("button", name="Approve plan", exact=True)
    await expect(approve).to_be_enabled()
    await activate(approve)
    confirm = page.get_by_role("dialog")
    await expect(confirm).to_be_visible()
    await activate(confirm.get_by_role("button", name="Approve plan", exact=True))
    await expect(page.get_by_role("heading", name="Run overview")).to_be_visible()
    published = page.get_by_role("link", name="Read decision brief")
    await expect(published).to_be_visible(timeout=30000)
    await activate(published)

    claim = page.get_by_role("button", name="Claim details", exact=True).first
    await activate(claim)
    await expect(page.get_by_role("dialog")).to_be_visible()
    await page.keyboard.press("Escape")
    await expect(claim).to_be_focused()
    await activate(page.get_by_role("link", name="Open in Evidence").first)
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

    await goto("/_gallery?role=founder", page.locator("main h1"))
    await activate(page.get_by_role("button", name="Open dialog example"))
    await expect(page.get_by_role("dialog")).to_be_visible()
    await page.keyboard.press("Escape")
    await context.close()
    assert not errors, errors
    print(
        "Keyboard actions passed across Landing, About, Studies, draft guard, edit tabs, plan approval, Run, Brief, Evidence, Persona and gallery."
    )


async def main():
    async with async_playwright() as p:
        chrome = os.getenv("BEBSHAX_QA_CHROMIUM")
        b = await p.chromium.launch(**({"executable_path": chrome} if chrome else {}))
        cases = [(w, t) for w in (320, 1200) for t in ("dark-en", "light-en")]
        cases.extend([(320, "dark-bn"), (320, "light-bn")])
        nested = await asyncio.gather(*(run(b, w, t) for w, t in cases))
        rows = [r for group in nested for r in group]
        report.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        failed = [
            r
            for r in rows
            if r["violations"] or r["issues"] or r["errors"] or r["overflow"] > 0
        ]
        print(f"{len(rows)} audited cases, {len(failed)} with findings")
        await keyboard_flows(b)
        await b.close()
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
