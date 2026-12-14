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

from .schema import TABLE_DESCRIPTION, SchemaError, check_stored, validate_rows
from .tables import PROJECTED, SCHEMA_VERSION, TABLES


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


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

    def _merge(self, table: str, data: pa.Table) -> int:
        """Insert rows whose (workspace_id, run_id, record_id) is new. Returns the table version afterwards."""
        dt = self.table(table)
        rows = data.num_rows
        if dt is None:
            write_deltalake(self.path(table), data, partition_by=["workspace_id"], mode="append",
                            description=TABLE_DESCRIPTION)
        elif rows:
            (dt.merge(data, predicate="t.workspace_id = s.workspace_id AND t.run_id = s.run_id AND t.record_id = s.record_id",
                      source_alias="s", target_alias="t")
               .when_not_matched_insert_all().execute())
        dt = self.table(table)
        return dt.version() if dt else -1

    def project_run(self, rec: dict) -> dict:
        """Validate every layer's rows and every target table first (SchemaError, nothing written), then MERGE."""
        missing = [k for k in ("workspace_id", "study_id", "run_id", "mode") if not rec.get(k)]
        if missing:
            raise SchemaError(f"Run record is missing required ids: {missing}.")
        rows = rows_for(rec, _now())
        data = {t: validate_rows(t, rows[t]) for t in PROJECTED}
        snapshot_id = f"snp_{rec['run_id']}"
        manifest = {**_common(rec, snapshot_id, _now()), "snapshot_id": snapshot_id, "versions_json": "{}",
                    "persona_pack": rec.get("persona_pack", ""), "synthetic": True}
        validate_rows("gold/snapshots", [manifest])
        for t in TABLES:
            check_stored(t, self.table(t))
        versions = {t: self._merge(t, data[t]) for t in PROJECTED}
        manifest["versions_json"] = json.dumps(versions, sort_keys=True)
        self._merge("gold/snapshots", validate_rows("gold/snapshots", [manifest]))
        return {"snapshot_id": snapshot_id, "versions": versions}

    def purge_run(self, workspace_id: str, run_id: str) -> None:
        """Deletion policy: remove the run everywhere and vacuum, so time travel cannot bring it back.

        Vacuum also drops the files older snapshots were pinned to. A run's own rows are identical in every
        table version after it landed (projection only appends, keyed by run), so surviving manifests are
        re-pinned to the post-purge versions and keep reading exactly the same results.
        """
        self.remove_runs(workspace_id, [run_id])

    def expire(self, workspace_id: str, keep_last: int) -> list[str]:
        """Retention policy, per workspace: keep the newest `keep_last` snapshotted runs, remove the rest.

        Runs are ordered by snapshot ingestion time (then run id). Every older run in this workspace is removed
        from every layer, its manifest included, exactly as purge_run does; then all tables are vacuumed, so the
        expired runs cannot come back through time travel either. The kept runs' manifests are re-pinned and read
        back the same results as before. Other workspaces are never expired by this call. Returns the run ids
        that were removed.
        """
        if keep_last < 1:
            raise ValueError("keep_last must be at least 1; use purge_run to delete a workspace's last run.")
        snaps = self.table("gold/snapshots")
        if snaps is None:
            return []
        rows = [r for r in snaps.to_pyarrow_dataset().to_table(columns=["workspace_id", "run_id", "ingested_at"])
                .to_pylist() if r["workspace_id"] == workspace_id]
        ordered = sorted(rows, key=lambda r: (r["ingested_at"], r["run_id"]), reverse=True)
        old = [r["run_id"] for r in ordered[keep_last:]]
        if old:
            self.remove_runs(workspace_id, old)
        return old

    def remove_runs(self, workspace_id: str, run_ids: list[str]) -> None:
        """Delete these runs of one workspace from every table, vacuum, and re-pin surviving manifests."""
        runs = ", ".join(f"'{_q(r)}'" for r in run_ids)
        where = f"workspace_id = '{_q(workspace_id)}' AND run_id IN ({runs})"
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
    claims = [{**c(x.get("claim_id") or x["id"]), "claim_id": x.get("claim_id") or x["id"],
               "kind": x.get("kind") or x.get("type"),
               "verdict": x.get("verdict") or x.get("support") or x.get("status"),
               "citation_count": len(x.get("citations") or [])}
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
