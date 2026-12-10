"""Verify a completed production snapshot against the input partition and its held-out control."""

from hashlib import sha256
import json
import os
from pathlib import Path

import duckdb
import pytest


ROOT = Path(__file__).resolve().parents[2]


def test_active_warehouse_matches_the_dart_partitions():
    catalog = os.getenv("RISKGRAPH_FILING_CATALOG")
    if not catalog:
        pytest.skip("requires the acquired filing catalog and an active broad ETL")
    rows = [json.loads(line) for line in Path(catalog).read_text().splitlines()]
    recipe = ROOT / "data/filing-recipe/source-catalog.jsonl"
    excluded = {record["document_id"] for record in map(json.loads, recipe.read_text().splitlines())
                if record["time_partition"] == "after_cutoff" and record["parts"]}
    assert len(excluded) == 9
    snapshot = json.loads((ROOT / ".scratch/dev03-etl/active.json").read_text())
    params = [snapshot["namespace"], snapshot["snapshot"]]
    with duckdb.connect(snapshot["duckdb_path"], read_only=True) as db:
        cursor = db.execute((ROOT / "db/duckdb/queries/filing_coverage.sql").read_text(), params * 2)
        columns = [col[0] for col in cursor.description]
        documents = {doc["document_id"]: doc for doc in (dict(zip(columns, values)) for values in cursor.fetchall())}
    assert excluded.isdisjoint(documents)
    for row in rows:
        doc = documents[row["document_id"]]
        assert doc["filing_company"] == row["filing_company"] and doc["dart_corp_code"] == row["dart_corp_code"]
        assert doc["published_at"] == row["published_at"] <= row["cutoff"]
        assert doc["index_company_label"] == row["index_company_label"] and doc["provenance_edges"] >= 2
        assert sha256(Path(snapshot["raw_paths"][row["capture_id"]]).read_bytes()).hexdigest() == row["sha256"]
    corpus = Path(snapshot["corpus_path"])
    assert not any(doc in source.name for source in corpus.glob("*.txt") for doc in excluded)


def test_checkout_contains_the_public_rehydration_recipe():
    import subprocess
    import sys

    recipe = ROOT / "data/filing-recipe"
    assert (recipe / "README.md").is_file()
    subprocess.run([sys.executable, "-B", str(recipe / "hydrate.py"), "--help"], check=True, capture_output=True)
    records = [json.loads(line) for line in (recipe / "source-catalog.jsonl").read_text().splitlines()]
    served = {r["document_id"] for r in records if r["time_partition"] == "as_of" and r["parts"]}
    held = {r["document_id"] for r in records if r["time_partition"] == "after_cutoff" and r["parts"]}
    assert len(served) == 34 and len(held) == 9 and served.isdisjoint(held)
