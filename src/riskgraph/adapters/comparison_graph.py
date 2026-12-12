"""Compare graph paths with the verified warehouse. Contract dates live in a separate database."""

from pathlib import Path
from typing import Literal, LiteralString, cast

import duckdb
from neo4j import Query, RoutingControl

from riskgraph.adapters.analysis_runtime import ActiveETL, linked_edges
from riskgraph.application.analysis import Evidence, GraphLineageMismatch
from riskgraph.domain.risk_paths import RiskPath, Step, connected, contract_period

DB = Path(__file__).resolve().parents[3] / "db"
SQL = DB / "duckdb" / "queries"


class RelationTimes:
    def __init__(self, db):
        self.db = db
        db.execute((DB / "duckdb/migrations/bench_001_relation_times.sql").read_text())

    def record(self, relation_id, evidence_id, known_on, *, valid_from=None, valid_to=None, replaced_at=None):
        self.db.execute(
            (SQL / "bench_load_times.sql").read_text(),
            [relation_id, evidence_id, known_on, valid_from, valid_to, replaced_at],
        )

    def known(self, cutoff: str, sources: list[str]) -> dict[str, dict[str, str]]:
        rows = self.db.execute((SQL / "bench_known_times.sql").read_text(), [cutoff, sources]).fetchall()
        result: dict[str, dict[str, str]] = {}
        for key, *values in rows:
            for field, value in zip(("valid_from", "valid_to", "replaced_at"), values, strict=True):
                if value is not None:
                    bounds = result.setdefault(key, {})
                    if bounds.setdefault(field, value.isoformat()) != value.isoformat():
                        raise ValueError("conflicting relationship bounds")
                    if "valid_from" in bounds and "valid_to" in bounds and bounds["valid_from"] >= bounds["valid_to"]:
                        raise ValueError("inverted relationship period")
        return result


class ComparisonGraph:
    def __init__(self, driver, snapshot: ActiveETL, library: list[Evidence], timing_db):
        self.driver = driver
        self.scope = {"namespace": snapshot.namespace, "snapshot": snapshot.snapshot}
        self.times = RelationTimes(timing_db)
        spans = {e.evidence_id: e for e in library}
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
            if edge["stance"] == "risk":
                span = spans[edge["span_id"]]
                start, end = contract_period(edge["kind"], span.quote)
                if start or end:
                    self.times.record(edge["relation_id"], span.evidence_id, span.published_at,
                                      valid_from=start, valid_to=end)

    def _query(self, file: Literal["bench_graph_inventory.cypher", "bench_risk_paths.cypher"], **params) -> list[dict]:
        text = (DB / "neo4j/queries" / file).read_text()
        query = Query(cast(LiteralString, text), timeout=8)
        records, _, _ = self.driver.execute_query(query, self.scope | params,
                                                  database_="neo4j", routing_=RoutingControl.READ)
        return [record.data() for record in records]

    def paths(self, company: str, cutoff: str, allowed: dict[str, Evidence], seeds: list[str]) -> list[RiskPath]:
        known = self.times.known(cutoff, list(allowed))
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
                steps.append(Step(key, span.evidence_id, span.published_at, **known.get(key, {})))
            first, second = record["relation_ids"]
            if connected(self.edges[first], self.edges[second]):
                paths.append((steps[0], steps[1]))
        return paths
