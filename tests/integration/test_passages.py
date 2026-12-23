"""The passages offered to a model, replayed on saved rankings of the real filings. No search or model is called."""
import json
from pathlib import Path

import pytest

from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts
from riskgraph.application.analysis import ETLNotReady, offered_segments

ROOT = Path(__file__).resolve().parents[2]


def test_passages_keep_the_evidence_that_the_search_found():
    run = json.loads((ROOT / "docs/benchmark/runs/20261211T032831Z-set-a.json").read_bytes())
    questions = {item["id"]: item for item in json.loads((ROOT / "db/seed/bench/set-a.json").read_bytes())["items"]}
    ports = LocalAnalysisPorts()
    try:
        library = {item.evidence_id: item for item in ports.evidence()}
    except ETLNotReady:
        pytest.skip("the local snapshot of original filings is not on this machine")
    if ports.etl()["run_id"] != run["snapshot"]:
        pytest.skip("the saved rankings belong to another snapshot")

    def complete(needs, spans):
        def holds(span, source):
            return span.document_id == source["document_id"] and "".join(source["quote"].split()) in "".join(span.quote.split())
        return all(any(holds(span, source) for span in spans for source in alternatives) for alternatives in needs)

    found, kept = set(), set()
    for row in run["rows"]:
        if (row["layout"], row["scope"]) != ("P", "company"):
            continue
        for key, ranked in row["ranked"].items():
            needs, evidence = questions[key]["gold"], [library[evidence_id] for evidence_id in ranked[:10]]
            if complete(needs, evidence):
                found.add((row["arm"], key))
            if complete(needs, offered_segments(evidence, questions[key]["question"], set(), library).values()):
                kept.add((row["arm"], key))
    # Cutting tables at sentence ends kept 27 of the 63. Sending whole stored spans in search order lost these three.
    assert len(found) == 63 and len(kept) >= 58, sorted(found - kept)
    assert {("keyword", "A13"), ("dense", "A01"), ("dense", "A13")} <= kept
