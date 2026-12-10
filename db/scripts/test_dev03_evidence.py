import json
from pathlib import Path

import dev03_evidence


def test_cutoff_is_inclusive_and_unverified_sources_are_excluded():
    rows = [
        {"document_id": "same-day", "status": "verified", "published_at": "2019-07-10"},
        {"document_id": "future", "status": "verified", "published_at": "2019-07-11"},
        {"document_id": "unverified", "status": "unverified", "published_at": None},
    ]
    assert [row["document_id"] for row in dev03_evidence.eligible_documents(rows, "2019-07-10")] == ["same-day"]


def test_partial_path_requires_abstention():
    path = {"evidence_ids": ["first", "second"]}
    assert dev03_evidence.verdict([path], {"first"}) == "abstain"
    assert dev03_evidence.verdict([path], {"first", "second"}) == "supported"


def test_manifest_has_three_dated_official_sources_and_locators():
    path = Path(__file__).resolve().parents[2] / "data/manifest.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert [row["published_at"] for row in rows] == ["2019-03-19", "2023-06-16", "2023-08-18"]
    assert all(row["source_url"].startswith("https://") and row["status"] == "verified" for row in rows)
    assert len({item["evidence_id"] for row in rows for item in row["evidence"]}) == 7


def test_autorag_paths_are_scoped_and_cannot_include_unapproved_ids():
    scope = "/corpus/dev03-comparison/scope"
    results = [
        {"source": f"{scope}/verified.txt"},
        {"source": f"{scope}/future.txt"},
        {"source": "/corpus/elsewhere/verified.txt"},
        {"source": f"{scope}/verified.txt"},
    ]
    assert dev03_evidence.scoped_seed_ids(results, scope, {"verified"}) == ["verified"]


def test_bond_disclosure_records_the_decision_without_asserting_settlement():
    report = dev03_evidence.manifest()[0]
    assert report["evidence"][0]["relations"][0]["type"] == "ANNOUNCED_BOND_ISSUANCE"


def test_web_evidence_joins_every_marker_and_edge_to_point_in_time_citations():
    root = Path(__file__).resolve().parents[2]
    package = json.loads((root / "data/web-evidence.json").read_text())
    catalog = {
        item["evidence_id"]: (document, item)
        for document in dev03_evidence.manifest()
        for item in document["evidence"]
    }
    for case in package["cases"]:
        assert case["price_series_status"] == "not_loaded"
        for reference in case["timeline"] + case["graph_edges"] + case["claims"]:
            sources = reference["citations"]
            assert sources
            for source in sources:
                record, item = catalog[source["evidence_id"]]
                assert source["published_at"] == record["published_at"] <= case["cutoff"]
                assert source["location"] == item["location"]
                assert source["source_url"] == item.get("capture_url", record["source_url"])
