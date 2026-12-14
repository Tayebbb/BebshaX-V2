import importlib.util
import json
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[3]
REPO = CORE.parents[1]
sys.path.insert(0, str(CORE))  # until the project packaging (INF-01) exists

from bebshax.agents.fake_llm import FakeLLM  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

_spec = importlib.util.spec_from_file_location("contracts_validate", REPO / "contracts" / "validate.py")
contracts_validate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contracts_validate)
EVENT_SCHEMA = Draft202012Validator(json.loads((REPO / "contracts" / "events.schema.json").read_text(encoding="utf-8")))

STUDY = {
    "decision_question": "ঢাকার অফিসকর্মীদের জন্য টিফিন সাবস্ক্রিপশন না প্রতি-খাবার পেমেন্ট?",
    "context": "Dhaka lunch delivery startup.",
    "scenarios": [{"id": "scn_A", "label": "A: monthly subscription", "description": "Monthly plan at 3,500 taka"},
                  {"id": "scn_B", "label": "B: pay per meal", "description": "150 taka per meal"}],
    "market": {"region": "bn_in_proxy", "age_min": 22, "age_max": 45},
}


class Harness:
    def __init__(self, run_id="run_T1", llm=None, persona_count=24, corpus=None, max_calls=400,
                 store=None, saver=None, gateway=None):
        self.run_id = run_id
        self.store = store or MemoryStore()
        self.store.register_run(run_id, "FAKE")
        self.llm = llm or FakeLLM()
        self.tools = FakeTools(self.store, persona_count=persona_count)
        if corpus is not None:
            self.tools.corpus = corpus
        if gateway is None:
            cfg = GatewayConfig()
            for t in Tier:
                cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
            gateway = Gateway(config=cfg, providers={"fake": self.llm.provider()})
        self.gateway = gateway
        self.gate = FakePublishGate()
        self.saver = saver or InMemorySaver()
        self.ctx = RunContext(run_id=run_id, mode=Mode.FAKE, budget=Budget(max_calls=max_calls, max_tokens=10**8))
        self.runner = self.new_runner()

    def new_runner(self):
        deps = Deps(run_id=self.run_id, workspace_id="ws_T", gateway=self.gateway, llm_ctx=self.ctx,
                    tools=self.tools.registry(), store=self.store, data=self.store, gate=self.gate)
        return ResearchRunner(deps, self.saver)

    @property
    def events(self):
        return self.store.events[self.run_id]

    def types(self):
        return [e["type"] for e in self.events]

    def assert_stream_valid(self):
        for e in self.events:
            errs = list(EVENT_SCHEMA.iter_errors(e))
            assert not errs, f"seq {e['seq']} {e['type']}: {errs[0].message}"
        problems = contracts_validate.stream_rules(self.events)
        assert not problems, problems

    def assert_stream_valid_prefix(self):
        """For a run paused at approval: every event valid, gapless, but no terminal event yet."""
        for e in self.events:
            errs = list(EVENT_SCHEMA.iter_errors(e))
            assert not errs, f"seq {e['seq']} {e['type']}: {errs[0].message}"
        assert [e["seq"] for e in self.events] == list(range(1, len(self.events) + 1))
        problems = [p for p in contracts_validate.stream_rules(self.events) if "terminal" not in p and not p.startswith("last event")]
        assert not problems, problems


def initial(seed=7, lang="bn", **study):
    return {"mode": "FAKE", "seed": seed, "lang": lang, "persona_pack": "bn_in_proxy", "study": {**STUDY, **study}}


@pytest.fixture
def harness():
    return Harness


def capture_search_queries(harness, monkeypatch):
    """Observe the fake tool inputs while exercising the normal registry."""
    queries = []
    search = FakeTools.search_evidence

    async def capture(tools, args, scope):
        queries.append(args["query"])
        return await search(tools, args, scope)

    monkeypatch.setattr(FakeTools, "search_evidence", capture)
    harness.runner = harness.new_runner()
    return queries
