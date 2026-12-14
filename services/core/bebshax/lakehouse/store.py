"""Write side of the research lakehouse: idempotent MERGE projection and versioned snapshot manifests.

`project_run(record)` takes one canonical run record (what Postgres holds after a run: events, responses,
claims, the ML-04 stats, ML-05 verdicts, accounting) and writes every layer. It returns the snapshot manifest:
the Delta version of each table right after this run's rows landed. Reading those versions later yields this
run's original results even after newer runs are written (time travel).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

from .tables import PROJECTED, SCHEMA_VERSION, TABLES


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Lakehouse:
    root: str   # local path in development; a gs:// URI on staging (AX-INF-01)

    def path(self, table: str) -> str:
        return os.path.join(self.root, *table.split("/")) if "://" not in self.root else f"{self.root}/{table}"

    def table(self, table: str, version: int | None = None) -> DeltaTable | None:
        try:
            return DeltaTable(self.path(table), version=version)
        except Exception:   # deltalake raises TableNotFoundError for a table never written
            return None

    def _merge(self, table: str, rows: list[dict]) -> int:
        """Insert rows whose (workspace_id, run_id, record_id) is new. Returns the table version afterwards."""
        schema = TABLES[table]
        data = pa.Table.from_pylist(rows, schema=schema)
        dt = self.table(table)
        if dt is None:
            write_deltalake(self.path(table), data, partition_by=["workspace_id"], mode="append")
        elif rows:
            (dt.merge(data, predicate="t.workspace_id = s.workspace_id AND t.run_id = s.run_id AND t.record_id = s.record_id",
                      source_alias="s", target_alias="t")
               .when_not_matched_insert_all().execute())
        dt = self.table(table)
        return dt.version() if dt else -1

    def project_run(self, rec: dict) -> dict:
        rows = rows_for(rec, _now())
        versions = {t: self._merge(t, rows[t]) for t in PROJECTED}
        snapshot_id = f"snp_{rec['run_id']}"
        base = _common(rec, snapshot_id, _now())
        manifest = {**base, "snapshot_id": snapshot_id, "versions_json": json.dumps(versions, sort_keys=True),
                    "persona_pack": rec.get("persona_pack", ""), "synthetic": True}
        self._merge("gold/snapshots", [manifest])
        return {"snapshot_id": snapshot_id, "versions": versions}

    def purge_run(self, workspace_id: str, run_id: str) -> None:
        """Deletion policy: remove the run everywhere and vacuum, so time travel cannot bring it back.

        Vacuum also drops the files older snapshots were pinned to. A run's own rows are identical in every
        table version after it landed (projection only appends, keyed by run), so surviving manifests are
        re-pinned to the post-purge versions and keep reading exactly the same results.
        """
        where = f"workspace_id = '{_q(workspace_id)}' AND run_id = '{_q(run_id)}'"
        for t in TABLES:
            dt = self.table(t)
            if dt is not None:
                dt.delete(where)
        current = {}
        for t in PROJECTED:
            dt = self.table(t)
            if dt is not None:
                dt.vacuum(retention_hours=0, enforce_retention_duration=False, dry_run=False)
                current[t] = dt.version()
        snaps = self.table("gold/snapshots")
        if snaps is not None:
            snaps.update(updates={"versions_json": "'" + _q(json.dumps(current, sort_keys=True)) + "'"})
            self.table("gold/snapshots").vacuum(retention_hours=0, enforce_retention_duration=False, dry_run=False)


def _q(s: str) -> str:
    return s.replace("'", "''")


def _common(rec: dict, record_id: str, now: str) -> dict:
    return {"workspace_id": rec["workspace_id"], "study_id": rec["study_id"], "run_id": rec["run_id"],
            "record_id": record_id, "schema_version": SCHEMA_VERSION, "mode": rec["mode"],
            "degraded": bool(rec.get("degraded")), "ingested_at": now}


def rows_for(rec: dict, now: str) -> dict[str, list[dict]]:
    c = lambda rid: _common(rec, rid, now)  # noqa: E731
    events = [{**c(f"ev{e['seq']}"), "seq": e["seq"], "type": e["type"],
               "node": (e.get("payload") or {}).get("node"), "ts": e.get("ts")} for e in rec.get("events", [])]
    responses = [{**c(f"{r['persona_id']}:{r['scenario_id']}:{r['variant']}:{a['question_id']}"),
                  "persona_id": r["persona_id"], "scenario_id": r["scenario_id"], "variant": r["variant"],
                  "question_id": a["question_id"], "likert": a.get("likert"), "choice": a.get("choice"),
                  "provenance": "SYNTHETIC"}
                 for r in rec.get("responses", []) if r["valid"] for a in r["answers"]
                 if "likert" in a or "choice" in a]
    claims = [{**c(x.get("claim_id") or x["id"]), "claim_id": x.get("claim_id") or x["id"], "kind": x.get("kind"),
               "verdict": x.get("verdict") or x.get("status"), "citation_count": len(x.get("citations", []))}
              for x in rec.get("claims", [])]
    stats = [{**c(s["stat_id"]), "stat_id": s["stat_id"], "question_id": s["question_id"],
              "scenario_id": s["scenario_id"], "variant": s["variant"], "kind": s["kind"], "n": s["n"],
              "value_json": json.dumps(s["value"], sort_keys=True)} for s in rec.get("stats", [])]
    verdicts = [{**c(v["base_delta_stat_id"]), "question_id": v["question_id"], "verdict": v["verdict"],
                 "base_delta_stat_id": v["base_delta_stat_id"], "flipped_in": ",".join(v.get("flipped_in", []))}
                for v in rec.get("verdicts", [])]
    acct = rec.get("accounting", {})
    valid = sum(1 for r in rec.get("responses", []) if r["valid"])
    summary = [{**c("summary"), "seed": rec.get("seed"), "n_valid": valid,
                "n_invalid": len(rec.get("responses", [])) - valid, "model_calls": acct.get("calls", 0),
                "tokens_in": acct.get("tokens_in", 0), "tokens_out": acct.get("tokens_out", 0),
                "cost_usd": float(acct.get("cost_usd", 0.0)), "finished_at": rec.get("finished_at")}]
    return {"bronze/run_events": events, "silver/responses": responses, "silver/claims": claims,
            "gold/panel_stats": stats, "gold/robustness": verdicts, "gold/run_summary": summary}
