"""Read back a completed ETL namespace and verify it against its original bytes."""

from collections import Counter
from datetime import date
from functools import cache
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re

from bs4 import BeautifulSoup
import duckdb
from pypdf import PdfReader
import pytest


ROOT = Path(__file__).resolve().parents[2]


def test_rebuild_receipt_matches_raw_spans_and_live_graph(monkeypatch):
    receipt_path = os.getenv("RISKGRAPH_REBUILD_RECEIPT")
    if not receipt_path:
        pytest.skip("requires an isolated rebuild receipt, raw captures and local Neo4j")
    monkeypatch.syspath_prepend(str(ROOT / "db/scripts"))
    from dev03_evidence import bolt
    from dev03_etl import list_rows, TABLES

    receipt = json.loads(Path(receipt_path).read_text())
    parameters = {key: receipt[key] for key in ("namespace", "snapshot")}
    keys = [parameters["namespace"], parameters["snapshot"]]
    queries = ROOT / "db/duckdb/queries"
    with duckdb.connect(receipt["staging_duckdb_path"], read_only=True) as db:
        selects = (queries / "dev03_etl_read.sql").read_text().strip().rstrip(";").split(";")
        tables = {table: list_rows(db.execute(sql, keys)) for table, sql in zip(TABLES, selects, strict=True)}
        staged = list_rows(db.execute((queries / "dev03_etl_lineage.sql").read_text(), keys))
    assert len(staged) == len(tables["relation"]) > 0
    assert {name: len(rows) for name, rows in tables.items()} == receipt["duckdb"]["after"]

    originals = {}
    for source in tables["source"]:
        raw = Path(receipt["raw_paths"][source["source_id"]]).read_bytes()
        assert sha256(raw).hexdigest() == source["raw_sha256"]
        originals[source["source_id"]] = raw

    @cache
    def page_text(source_id, page):
        raw = originals[source_id]
        text = (PdfReader(BytesIO(raw)).pages[page - 1].extract_text() if page
                else BeautifulSoup(raw, "html.parser").get_text(" ", strip=True))
        return " ".join(text.split())

    spans = {row["span_id"]: row for row in tables["span"]}
    for span in spans.values():
        page = page_text(span["source_id"], span["page"])
        assert sha256(page.encode()).hexdigest() == span["normalized_sha256"]
        assert span["location"] and page[span["start_offset"]:span["end_offset"]] == span["quote"]
    for doc in tables["document"]:
        witness = spans[doc["date_span_id"]]
        assert witness["document_id"] == doc["document_id"]
        found = re.findall(r"(\d{4})(?:[-.]|년\s*)(\d{1,2})(?:[-.]|월\s*)(\d{1,2})", witness["quote"])
        assert doc["published_at"] in {date(*map(int, parts)) for parts in found}

    entities = {row["entity_id"]: row["name"] for row in tables["entity"]}
    expected = Counter((entities[r["origin_id"]], entities[r["target_id"]], "RG_ETL_" + r["kind"],
                        r["document_id"], str(r["published_at"]), r["location"], r["start_offset"],
                        r["end_offset"], r["quote"], r["raw_sha256"]) for r in staged)
    assert all(count == 1 for count in expected.values())
    query = (ROOT / "db/neo4j/queries/dev03_etl_relations_at.cypher").read_text()
    counts_query = (ROOT / "db/neo4j/queries/dev03_etl_counts.cypher").read_text()
    cutoff = max(str(doc["published_at"]) for doc in tables["document"])
    fields = ("origin", "target", "relationship_type", "document_id", "published_at",
              "location", "start_offset", "end_offset", "quote", "source_sha256")
    actual = Counter()
    with bolt() as driver:
        counts = driver.execute_query(counts_query, parameters, database_="neo4j").records
        assert counts[0].data() == receipt["neo4j"]["after"]
        for kind in {row["kind"] for row in staged}:
            records = driver.execute_query(query, parameters | {"kind": kind, "cutoff": cutoff}, database_="neo4j").records
            actual.update(tuple(record[name] for name in fields) for record in records)
    assert actual == expected
    assert sum(actual.values()) == counts[0]["relationships"]
