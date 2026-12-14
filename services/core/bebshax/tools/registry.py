"""Typed tool registry (05 §3). Owner: Samprity. Implementations come from their module owners
(Pantha: select_personas ML-02, compute_stats ML-04, compute_robustness ML-05,
search_evidence BE-06, resolve_citation BE-07) and plug in behind these signatures.

Every call:
  - checks the calling node may use this tool (NODE_TOOLS, 05 §2 table)
  - validates args against contracts/agent/tools.schema.json  (<tool>_in)
  - injects the Scope (workspace_id, run_id) — never taken from LLM-supplied args
  - enforces the timeout
  - validates the result (<tool>_out)
  - emits tool.called / tool.completed with redacted summaries
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal

from jsonschema import Draft202012Validator

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"
Permission = Literal["read_run", "write_run", "network"]


@dataclass(frozen=True)
class Scope:
    workspace_id: str
    run_id: str


Impl = Callable[[dict, Scope], Awaitable[dict]]
Summarize = Callable[[dict], str]


@dataclass
class ToolSpec:
    name: str
    permission: Permission
    timeout_s: float
    idempotent: bool
    summarize_args: Summarize
    summarize_result: Summarize


class ToolError(Exception):
    def __init__(self, tool: str, message: str):
        super().__init__(f"{tool}: {message}")
        self.tool = tool


def _count(key: str, noun: str) -> Summarize:
    return lambda d: f"{len(d.get(key, []))} {noun}."


SPECS: dict[str, ToolSpec] = {s.name: s for s in [
    ToolSpec("search_evidence", "read_run", 10.0, True,
             lambda _: "Evidence search requested.", _count("hits", "passages found")),
    ToolSpec("select_personas", "read_run", 20.0, True,
             lambda a: f"{a['size']} personas requested (minimum {a['min_personas']}).",
             lambda r: (f"Selected {len(r['personas'])} of {r['selection_meta']['candidates_after_filter']} candidates."
                        if r["status"] == "SELECTED" else "Abstained: not enough matching personas.")),
    ToolSpec("compute_stats", "read_run", 30.0, True,
             lambda a: f"Seed {a['seed']}, variant {a.get('variant', 'BASE')}.",
             lambda r: f"{len(r['stats'])} statistics from {r['n_valid']} valid responses."),
    ToolSpec("compute_robustness", "read_run", 30.0, True,
             lambda a: f"Variants: {', '.join(a['variants'])}.", _count("verdicts", "verdicts")),
    ToolSpec("resolve_citation", "read_run", 5.0, True,
             lambda a: f"{a['target_kind']} citation.",
             lambda r: "Resolved." if r["resolved"] else f"Not resolved ({r.get('reason', 'NOT_FOUND')})."),
]}


# Which node may call which tool (05 §2). Nodes that read untrusted text get read-only tools only.
# fetch_url (P1, approved domains only) joins evidence_analyst when BE-06 ships it.
NODE_TOOLS: dict[str, frozenset[str]] = {
    # resolve_citation is read-only and run-scoped: it re-reads passages after a restart (BE-06).
    "evidence_analyst": frozenset({"search_evidence", "resolve_citation"}),
    "select_panel": frozenset({"select_personas"}),
    "stats": frozenset({"compute_stats"}),
    "robustness": frozenset({"compute_stats", "compute_robustness"}),
    "critic": frozenset({"resolve_citation", "search_evidence"}),
    # The read-only MCP server (AI-13, ADR-007): external agents get search and persona preview only.
    "mcp": frozenset({"search_evidence", "select_personas"}),
}


class ToolNotPermitted(Exception):
    def __init__(self, node: str, tool: str):
        super().__init__(f"node {node!r} may not call {tool!r}")
        self.node, self.tool = node, tool


def _validators() -> dict[str, Draft202012Validator]:
    schema = json.loads((CONTRACTS / "agent" / "tools.schema.json").read_text(encoding="utf-8"))
    out = {}
    for name in SPECS:
        for side in ("in", "out"):
            out[f"{name}_{side}"] = Draft202012Validator(
                {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{name}_{side}"})
    return out


EventSink = Callable[[str, dict, str | None], Awaitable[None]]  # (type, payload, dedupe_key)


@dataclass
class ToolRegistry:
    impls: dict[str, Impl]
    _v: dict[str, Draft202012Validator] = field(default_factory=_validators, repr=False)

    def __post_init__(self) -> None:
        missing = set(SPECS) - set(self.impls)
        if missing:
            raise ValueError(f"no implementation for tools: {sorted(missing)}")

    async def call(self, name: str, args: dict, scope: Scope, *, node: str, on_event: EventSink | None = None,
                   call_id: str | None = None, dedupe_prefix: str | None = None) -> dict:
        if name not in NODE_TOOLS.get(node, frozenset()):
            raise ToolNotPermitted(node, name)  # a programming error or a hijacked node: never silently allowed
        spec = SPECS[name]
        self._check(f"{name}_in", args, name, "arguments")
        key = f"{dedupe_prefix}:{call_id}" if dedupe_prefix and call_id else None
        if on_event:
            await on_event("tool.called", {"tool": name, "call_id": call_id or "", "args_summary": spec.summarize_args(args)},
                           f"{key}:called" if key else None)
        t0 = time.monotonic()
        try:
            result = await asyncio.wait_for(self.impls[name](args, scope), spec.timeout_s)
        except asyncio.TimeoutError:
            raise ToolError(name, f"timed out after {spec.timeout_s}s") from None
        self._check(f"{name}_out", result, name, "result")
        if on_event:
            await on_event("tool.completed", {
                "tool": name, "call_id": call_id or "", "result_summary": spec.summarize_result(result),
                "duration_ms": int((time.monotonic() - t0) * 1000), "ok": True}, f"{key}:completed" if key else None)
        return result

    def _check(self, which: str, obj: Any, tool: str, what: str) -> None:
        err = next(iter(sorted(self._v[which].iter_errors(obj), key=lambda e: list(e.absolute_path))), None)
        if err:
            path = "/".join(map(str, err.absolute_path)) or "<root>"
            message = "schema validation failed" if tool == "search_evidence" else err.message[:200]
            raise ToolError(tool, f"invalid {what} at {path}: {message}")
