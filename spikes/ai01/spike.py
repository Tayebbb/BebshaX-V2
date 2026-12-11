"""AI-01 LangGraph spike (ADR-001). Throwaway code: answers go/no-go, not production.

Proves, against real Postgres:
  1. Send fan-out over N=24 items merged by a list reducer.
  2. interrupt() in one process, Command(resume=...) in a NEW process (worker restart),
     with PostgresSaver and thread_id = run_id.
  3. A hard crash (os._exit) mid fan-out, then a NEW process continues the run:
     no duplicated side effects for steps that already completed.

Side effects are modelled the way 04 §5 prescribes: every node is keyed by step_key in a
`run_step` table; a completed step returns its stored output instead of calling the model again.
`model_call` rows are the side effect we must never duplicate. `attempt` rows count raw node
executions, so we can see what LangGraph itself re-executes.

Usage (each subcommand is a separate process = a separate worker):
  python spike.py start    <run_id>
  python spike.py resume   <run_id> [--crash-after K]
  python spike.py continue <run_id>
  python spike.py report   <run_id>
DATABASE_URL must point at Postgres (run_spike.py provides one via pgserver).
"""
from __future__ import annotations

import asyncio
import json
import operator
import os
import random
import sys
from typing import Annotated, TypedDict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

N_ITEMS = 24
DB = os.environ["DATABASE_URL"]
CRASH_AFTER = int(os.environ.get("SPIKE_CRASH_AFTER", "0"))  # 0 = never

DDL = """
create schema if not exists spike;
create table if not exists spike.run_step (
  run_id text, step_key text, output jsonb, primary key (run_id, step_key));
create table if not exists spike.model_call (
  id bigserial primary key, run_id text, step_key text, created_at timestamptz default now());
create table if not exists spike.attempt (
  id bigserial primary key, run_id text, step_key text, pid int, created_at timestamptz default now());
create table if not exists spike.run_event (
  run_id text, step_key text, type text, primary key (run_id, step_key, type));
"""

pool: AsyncConnectionPool | None = None


class State(TypedDict, total=False):
    run_id: str
    plan: dict
    approved_plan: dict
    responses: Annotated[list[dict], operator.add]  # reducer merges fan-out results
    summary: dict


class Item(TypedDict):
    run_id: str
    i: int


# ---------- idempotency helpers (the run_step pattern) ----------

async def record_attempt(run_id: str, step_key: str) -> None:
    async with pool.connection() as c:
        await c.execute("insert into spike.attempt(run_id, step_key, pid) values (%s,%s,%s)",
                        (run_id, step_key, os.getpid()))


async def step_once(run_id: str, step_key: str, fn) -> dict:
    """Return the stored output if step_key completed; else run fn, then store. At-least-once
    for an in-flight step, exactly-once for completed ones."""
    async with pool.connection() as c:
        row = await (await c.execute(
            "select output from spike.run_step where run_id=%s and step_key=%s", (run_id, step_key))).fetchone()
    if row:
        return row[0]
    out = await fn()
    async with pool.connection() as c:
        await c.execute(
            "insert into spike.run_step(run_id, step_key, output) values (%s,%s,%s) on conflict do nothing",
            (run_id, step_key, json.dumps(out)))
    return out


async def fake_model_call(run_id: str, step_key: str, payload: dict) -> dict:
    await asyncio.sleep(random.uniform(0.05, 0.4))  # varied latency so tasks finish out of order
    async with pool.connection() as c:
        await c.execute("insert into spike.model_call(run_id, step_key) values (%s,%s)", (run_id, step_key))
    return payload


async def completed_respond_steps(run_id: str) -> int:
    async with pool.connection() as c:
        row = await (await c.execute(
            "select count(*) from spike.run_step where run_id=%s and step_key like 'respond:%%'", (run_id,))).fetchone()
    return row[0]


# ---------- nodes ----------

async def plan(state: State) -> State:
    rid = state["run_id"]
    await record_attempt(rid, "plan")
    out = await step_once(rid, "plan", lambda: fake_model_call(rid, "plan", {"items": N_ITEMS, "version": 1}))
    return {"plan": out}


async def await_approval(state: State) -> State:
    rid = state["run_id"]
    await record_attempt(rid, "await_approval")
    # Everything before interrupt() re-executes on resume, so it must be idempotent.
    async with pool.connection() as c:
        await c.execute("insert into spike.run_event values (%s,'await_approval','plan.ready') on conflict do nothing", (rid,))
    decision = interrupt({"plan": state["plan"], "question": "approve?"})
    return {"approved_plan": decision["plan"]}


def fan_out(state: State) -> list[Send]:
    n = state["approved_plan"]["items"]
    return [Send("respond", {"run_id": state["run_id"], "i": i}) for i in range(n)]


async def respond(item: Item) -> State:
    rid, i = item["run_id"], item["i"]
    key = f"respond:{i}"
    await record_attempt(rid, key)
    if CRASH_AFTER and await completed_respond_steps(rid) >= CRASH_AFTER:
        print(f"[pid {os.getpid()}] simulated worker crash during {key}", flush=True)
        os._exit(137)
    out = await step_once(rid, key, lambda: fake_model_call(rid, key, {"i": i, "likert": 1 + i % 5}))
    return {"responses": [out]}


async def join(state: State) -> State:
    rid = state["run_id"]
    await record_attempt(rid, "join")
    idx = sorted(r["i"] for r in state["responses"])
    return {"summary": {"n": len(idx), "unique": len(set(idx)), "mean": sum(r["likert"] for r in state["responses"]) / len(idx)}}


def build():
    g = StateGraph(State)
    g.add_node("plan", plan)
    g.add_node("await_approval", await_approval)
    g.add_node("respond", respond)
    g.add_node("join", join)
    g.add_edge(START, "plan")
    g.add_edge("plan", "await_approval")
    g.add_conditional_edges("await_approval", fan_out, ["respond"])
    g.add_edge("respond", "join")
    g.add_edge("join", END)
    return g


# ---------- entrypoints ----------

async def main(cmd: str, run_id: str) -> None:
    global pool
    async with await AsyncConnection.connect(DB, autocommit=True) as c:
        await c.execute(DDL)
    # The saver needs dict rows; our helpers use tuple rows, so they get their own pool.
    saver_pool = AsyncConnectionPool(DB, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}, open=False)
    pool = AsyncConnectionPool(DB, kwargs={"autocommit": True}, open=False)
    await saver_pool.open()
    await pool.open()
    try:
        saver = AsyncPostgresSaver(saver_pool)
        await saver.setup()
        app = build().compile(checkpointer=saver)
        config = {"configurable": {"thread_id": run_id}, "max_concurrency": 8}

        if cmd == "start":
            r = await app.ainvoke({"run_id": run_id}, config, durability="sync")
            print("interrupted:", "__interrupt__" in r, flush=True)
        elif cmd == "resume":
            r = await app.ainvoke(Command(resume={"plan": {"items": N_ITEMS, "version": 1}}), config, durability="sync")
            print("summary:", r.get("summary"), flush=True)
        elif cmd == "continue":
            snap = await app.aget_state(config)
            print("next before continue:", snap.next, "tasks pending:", len(snap.tasks), flush=True)
            r = await app.ainvoke(None, config, durability="sync")
            print("summary:", r.get("summary"), flush=True)
        elif cmd == "report":
            async with pool.connection() as c:
                async def q(sql):
                    return (await (await c.execute(sql, (run_id,))).fetchall())
                mc = await q("select step_key, count(*) from spike.model_call where run_id=%s group by 1 having count(*)>1")
                att = await q("select step_key, count(*) from spike.attempt where run_id=%s group by 1 order by 1")
                pids = await q("select count(distinct pid) from spike.attempt where run_id=%s")
                ev = await q("select count(*) from spike.run_event where run_id=%s")
                total = await q("select count(*) from spike.model_call where run_id=%s")
            snap = await app.aget_state(config)
            print(json.dumps({
                "final_summary": snap.values.get("summary"),
                "model_calls_total": total[0][0],
                "duplicated_model_calls": [list(r) for r in mc],
                "node_executions": {k: n for k, n in att},
                "processes_involved": pids[0][0],
                "plan_ready_events": ev[0][0],
                "graph_finished": snap.next == (),
            }, indent=1), flush=True)
    finally:
        await pool.close()
        await saver_pool.close()


if __name__ == "__main__":
    if sys.platform == "win32":  # psycopg async needs a selector loop on Windows; prod (Linux) does not
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    args = sys.argv[1:]
    if "--crash-after" in args:
        k = args.index("--crash-after")
        os.environ["SPIKE_CRASH_AFTER"] = args[k + 1]
        CRASH_AFTER = int(args[k + 1])
        del args[k:k + 2]
    random.seed(os.getpid())
    asyncio.run(main(args[0], args[1]))
