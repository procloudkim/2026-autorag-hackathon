"""Compare graph paths with the verified warehouse. Contract dates live in a separate database."""

from dataclasses import replace
from pathlib import Path
from typing import Literal, LiteralString, cast

import duckdb
from neo4j import Query, RoutingControl

from riskgraph.adapters.analysis_runtime import ActiveETL, linked_edges
from riskgraph.application.analysis import Evidence, GraphLineageMismatch, path_kind
from riskgraph.domain.risk_paths import (
    RiskPath,
    Step,
    connected,
    contract_notice,
    contract_period,
)

DB = Path(__file__).resolve().parents[3] / "db"
SQL = DB / "duckdb" / "queries"


class RelationTimes:
    def __init__(self, db):
        self.db = db
        self.loaded: set[tuple[str, str]] = set()
        db.execute((DB / "duckdb/migrations/bench_001_relation_times.sql").read_text())

    def record(self, relation_id, evidence_id, known_on, *, valid_from=None, valid_to=None, replaced_at=None):
        self.db.execute(
            (SQL / "bench_load_times.sql").read_text(),
            [relation_id, evidence_id, known_on, valid_from, valid_to, replaced_at],
        )

    def load_contract(self, key: str, kind: str, span: Evidence) -> None:
        if (key, span.evidence_id) in self.loaded:
            return
        start, end = contract_period(kind, span.quote)
        if start or end:
            self.record(key, span.evidence_id, span.published_at, valid_from=start, valid_to=end)
        self.loaded.add((key, span.evidence_id))

    def load_notice(self, key: str, kind: str, original: Evidence, notice: Evidence) -> None:
        if ((key, notice.evidence_id) in self.loaded or notice.document_id == original.document_id
                or notice.published_at < original.published_at):
            return
        change = contract_notice(kind, original.document_id, notice.quote, notice.published_at)
        if change:
            self.record(key, notice.evidence_id, notice.published_at, **change)
        self.loaded.add((key, notice.evidence_id))

    def known(self, cutoff: str, sources: list[str], requested: set[str] | None = None) -> dict[str, dict[str, str]]:
        rows = self.db.execute((SQL / "bench_known_times.sql").read_text(), [cutoff, sources]).fetchall()
        result: dict[str, dict[str, str]] = {}
        for key, *values in rows:
            if requested is not None and key not in requested:
                continue
            for field, value in zip(("valid_from", "valid_to", "replaced_at"), values, strict=True):
                if value is not None:
                    bounds = result.setdefault(key, {})
                    if bounds.setdefault(field, value.isoformat()) != value.isoformat():
                        raise ValueError("conflicting relationship bounds")
                    if "valid_from" in bounds and "valid_to" in bounds and bounds["valid_from"] >= bounds["valid_to"]:
                        raise ValueError("inverted relationship period")
        return result


class ComparisonGraph:
    def __init__(self, driver, snapshot: ActiveETL, timing_db):
        self.driver = driver
        self.scope = {"namespace": snapshot.namespace, "snapshot": snapshot.snapshot}
        self.times = RelationTimes(timing_db)
        with duckdb.connect(str(snapshot.warehouse), read_only=True) as db:
            rows = db.execute((SQL / "dev03_etl_lineage.sql").read_text(), list(self.scope.values())).fetchall()
        inventory = self._query("bench_graph_inventory.cypher")
        if not rows or len(rows) != len(inventory):
            raise GraphLineageMismatch
        self.edges = {}
        for row, edge in zip(rows, inventory, strict=True):
            if (*row[:6], row[6].isoformat(), row[7]) != tuple(edge.values()):
                raise GraphLineageMismatch
            self.edges[edge["relation_id"]] = edge

    def dated(self, paths: list[RiskPath], cutoff: str, allowed: dict[str, Evidence]) -> list[RiskPath]:
        requested = {step.relation_id for path in paths for step in path}
        notices = [s for s in allowed.values() if "접수번호" in s.quote and s.published_at <= cutoff]
        for key, edge in self.edges.items():
            if edge["stance"] != "risk" or edge["span_id"] not in allowed or edge["published_at"] > cutoff:
                continue
            span = allowed[edge["span_id"]]
            try:
                self.times.load_contract(key, edge["kind"], span)
            except ValueError:
                if key in requested:
                    raise
                continue
            if key in requested:
                for notice in notices:
                    self.times.load_notice(key, edge["kind"], span, notice)
        known = self.times.known(cutoff, list(allowed), requested)

        def dated_step(step: Step) -> Step:
            return replace(step, **known.get(step.relation_id, {}))

        return [(dated_step(a), dated_step(b)) for a, b in paths]

    def _query(self, file: Literal["bench_graph_inventory.cypher", "bench_risk_paths.cypher"], **params) -> list[dict]:
        text = (DB / "neo4j/queries" / file).read_text()
        query = Query(cast(LiteralString, text), timeout=8)
        records, _, _ = self.driver.execute_query(query, self.scope | params,
                                                  database_="neo4j", routing_=RoutingControl.READ)
        return [record.data() for record in records]

    def paths(self, company: str, cutoff: str, allowed: dict[str, Evidence], seeds: list[str]) -> list[RiskPath]:
        records = self._query("bench_risk_paths.cypher", company=company, cutoff=cutoff,
                              allowed_ids=list(allowed), seed_ids=seeds)
        paths: list[RiskPath] = []
        for record in records:
            if (linked_edges(record, allowed) is None or record["entities"][0] != company
                    or not set(record["evidence_ids"]).intersection(seeds) or len(record["relation_ids"]) != 2):
                raise GraphLineageMismatch
            steps = []
            for i, key in enumerate(record["relation_ids"]):
                edge = self.edges.get(key)
                span = allowed[record["evidence_ids"][i]]
                if (not edge or edge["span_id"] != span.evidence_id or edge["kind"] != record["relations"][i]
                        or edge["document_id"] != span.document_id or edge["published_at"] != span.published_at
                        or span.published_at > cutoff or edge["stance"] != "risk"
                        or span.entities.get(edge["origin_id"]) != record["entities"][i]
                        or span.entities.get(edge["target_id"]) != record["entities"][i + 1]):
                    raise GraphLineageMismatch
                steps.append(Step(key, span.evidence_id, span.published_at))
            first, second = record["relation_ids"]
            if path_kind(record) == "risk" and connected(self.edges[first], self.edges[second]):
                paths.append((steps[0], steps[1]))
        return paths
