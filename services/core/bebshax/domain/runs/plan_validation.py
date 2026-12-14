"""ResearchPlan schema, contract-rule validation, and server-side estimate helpers."""
from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

_CONTRACTS = Path(__file__).resolve().parents[5] / "contracts"
_TOKENS_PER_CALL = 2500
_RUNNABLE_VARIANTS = frozenset({"PARAPHRASE", "REORDER", "ALT_MODEL"})
_MAX_EVIDENCE_DECISIONS = 3


@lru_cache(maxsize=1)
def _research_plan_schema() -> dict[str, Any]:
    s = json.loads((_CONTRACTS / "agent" / "research_plan.schema.json").read_text(encoding="utf-8"))
    s.pop("$schema", None)
    s.pop("$id", None)
    return s


@lru_cache(maxsize=1)
def _contract_rules() -> Any:
    spec = importlib.util.spec_from_file_location("bebshax_contract_rules", _CONTRACTS / "validate.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validate_research_plan(plan: dict[str, Any]) -> list[str]:
    """Return C-02 schema and cross-field invariant errors for a ResearchPlan."""
    validator = Draft202012Validator(_research_plan_schema())
    schema_errs = [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:160]}"
        for e in validator.iter_errors(plan)
    ]
    if schema_errs:
        return schema_errs
    return list(_contract_rules().plan_rules(plan))


def estimate_plan(plan: dict[str, Any], n_scenarios: int) -> dict[str, int]:
    """Compute server-side estimate of model calls and tokens."""
    panel = int(plan["panel_spec"]["size"]) * max(1, n_scenarios)
    variants = (
        len(_RUNNABLE_VARIANTS & set(plan["sensitivity"]["variants"]))
        if plan["sensitivity"]["enabled"]
        else 0
    )
    evidence = _MAX_EVIDENCE_DECISIONS + 1
    calls = 1 + evidence + panel * (1 + variants) + 1 + 1
    return {"calls": calls, "tokens": calls * _TOKENS_PER_CALL}


def plans_equal(submitted: dict[str, Any], current: dict[str, Any] | None) -> bool:
    """Compare two ResearchPlans ignoring server-computed estimate."""
    if current is None:
        return False
    s_norm = {k: v for k, v in submitted.items() if k != "estimate"}
    c_norm = {k: v for k, v in current.items() if k != "estimate"}
    return s_norm == c_norm
