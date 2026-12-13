"""Run one study through the agent core's public entry points, with optional injected latency and
provider faults. Used by EV-01 (evals), EV-04 (edge), EV-05 (load) and EV-06 (chaos).

Only public interfaces are used: ResearchRunner, Deps, the ports' in-memory stand-ins, the Gateway
and FakeLLM. Nothing here changes agent behaviour; faults are injected at the provider boundary.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "services" / "core") not in sys.path:
    sys.path.insert(0, str(REPO / "services" / "core"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from bebshax.agents.fake_llm import FakeLLM  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier  # noqa: E402
from bebshax.llm.types import FailureKind, ModelRequest, ProviderError, ProviderResult  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402

GOLDEN = REPO / "evals" / "golden"
STUDY_KEYS = ("title", "decision_question", "context", "scenarios", "market")
TERMINAL_EVENTS = {"run.completed", "run.failed", "run.cancelled"}


def load_golden(only: set[str] | None = None) -> list[dict]:
    studies = [json.loads(p.read_text("utf-8")) for p in sorted((GOLDEN / "studies").glob("*.json"))]
    return [g for g in studies if not only or g["id"] in only]


@dataclass
class Faults:
    """Provider-boundary fault injection (EV-05 latency, EV-06 429/timeout, E18).

    latency_s       added to every call (simulates provider latency; FAKE is otherwise instant)
    fail            FailureKind raised for matching calls
    match           prompt-id prefix the failures apply to (None = every call)
    after / count   skip the first `after` matching calls, then fail the next `count` (None = forever)
    """

    latency_s: float = 0.0
    fail: FailureKind | None = None
    match: str | None = None
    after: int = 0
    count: int | None = None
    seen: int = field(default=0, init=False)
    injected: int = field(default=0, init=False)

    def should_fail(self, req: ModelRequest) -> bool:
        if self.fail is None or (self.match and not req.prompt_id.startswith(self.match)):
            return False
        self.seen += 1
        if self.seen <= self.after:
            return False
        if self.count is not None and self.injected >= self.count:
            return False
        self.injected += 1
        return True


@dataclass
class FaultyProvider:
    """Wraps a provider; sleeps `latency_s` per call and raises the configured ProviderError."""

    inner: Any
    faults: Faults
    sleep: Callable[[float], Any] = asyncio.sleep

    @property
    def name(self) -> str:
        return self.inner.name

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult:
        if self.faults.latency_s:
            await self.sleep(self.faults.latency_s)
        if self.faults.should_fail(req):
            raise ProviderError(self.faults.fail, "injected by eval harness")  # type: ignore[arg-type]
        return await self.inner.generate(model, req)

    async def embed(self, model: str, texts: list[str]):
        return await self.inner.embed(model, texts)


async def _no_sleep(_s: float) -> None:
    return None


def fake_gateway(
    llm: FakeLLM | None = None,
    *,
    faults: Faults | None = None,
    secondary: bool = False,
    fast_retries: bool = True,
) -> Gateway:
    """FAKE gateway. `secondary=True` adds a second FAKE route so failover can be exercised;
    `faults` apply to the primary only. `fast_retries` skips retry back-off sleeps (not the
    injected latency)."""
    llm = llm or FakeLLM()
    primary: Any = llm.provider()
    if faults is not None:
        primary = FaultyProvider(primary, faults)
    providers: dict[str, Any] = {"fake": primary}
    cfg = GatewayConfig()
    for t in Tier:
        routes = [Route("fake", f"fake-{t.value}")]
        if secondary:
            routes.append(Route("fake_secondary", f"fake2-{t.value}"))
        cfg.routes[(Mode.FAKE, t)] = routes
    if secondary:
        sec = llm.provider()
        sec.name = "fake_secondary"
        providers["fake_secondary"] = sec
    kw: dict[str, Any] = {"sleep": _no_sleep} if fast_retries else {}
    return Gateway(config=cfg, providers=providers, **kw)


@dataclass
class StudyRun:
    run_id: str
    study_id: str
    lang: str
    status: str
    degraded: bool
    calls: int
    wall_s: float
    store: MemoryStore
    ctx: RunContext
    gateway: Gateway
    runner: ResearchRunner

    @property
    def events(self) -> list[dict]:
        return self.store.events[self.run_id]

    @property
    def failure(self) -> dict | None:
        return next((e["payload"]["failure"] for e in self.events if e["type"] == "run.failed"), None)

    def model_calls(self, status: str | None = "ok") -> list[Any]:
        return [r for r in self.gateway.recorder.records if status is None or r.status == status]


def make_runner(
    run_id: str,
    *,
    gateway: Gateway,
    mode: Mode = Mode.FAKE,
    store: MemoryStore | None = None,
    saver: Any = None,
    max_calls: int = 400,
    allow_failover: bool = True,
    persona_count: int = 24,
    corpus: list[dict] | None = None,
) -> tuple[ResearchRunner, MemoryStore, RunContext]:
    store = store or MemoryStore()
    if run_id not in store.modes:
        store.register_run(run_id, mode.value)
    ctx = RunContext(
        run_id=run_id,
        mode=mode,
        budget=Budget(max_calls=max_calls, max_tokens=2_000_000),
        allow_failover=allow_failover,
    )

    async def on_event(type_: str, payload: dict) -> None:
        # The worker must forward gateway events (model.degraded, BR-11) into the run stream.
        await store.emit(run_id, type_, None, payload, f"{type_}:{json.dumps(payload, sort_keys=True)}")

    ctx.on_event = on_event
    tools = FakeTools(store, persona_count=persona_count)
    if corpus is not None:
        tools.corpus = corpus
    deps = Deps(
        run_id=run_id,
        workspace_id="ws_eval",
        gateway=gateway,
        llm_ctx=ctx,
        tools=tools.registry(),
        store=store,
        data=store,
        gate=FakePublishGate(),
    )
    return ResearchRunner(deps, saver if saver is not None else InMemorySaver()), store, ctx


async def run_study(
    study: dict,
    *,
    run_id: str | None = None,
    mode: Mode = Mode.FAKE,
    gateway: Gateway | None = None,
    auto_approve: bool = True,
    **runner_kw: Any,
) -> StudyRun:
    sid = study.get("id", "adhoc")
    run_id = run_id or f"run_E{sid.replace('-', '')}"
    gateway = gateway or fake_gateway()
    runner, store, ctx = make_runner(run_id, gateway=gateway, mode=mode, **runner_kw)
    t0 = time.perf_counter()
    out = await runner.start(
        {
            "mode": mode.value,
            "seed": 42,
            "lang": study.get("lang", "en"),
            "persona_pack": "bn_in_proxy",
            "study": {k: study[k] for k in STUDY_KEYS if k in study},
        }
    )
    if auto_approve and out.status == "AWAITING_APPROVAL":
        out = await runner.approve()
    return StudyRun(
        run_id=run_id,
        study_id=sid,
        lang=study.get("lang", "en"),
        status=out.status,
        degraded=ctx.degraded,
        calls=ctx.budget.used_calls,
        wall_s=time.perf_counter() - t0,
        store=store,
        ctx=ctx,
        gateway=gateway,
        runner=runner,
    )
