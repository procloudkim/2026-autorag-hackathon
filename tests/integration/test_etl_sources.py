"""Independent checks on the three real public filings and a mutated copy in memory."""

from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def originals(monkeypatch):
    raw = os.getenv("RISKGRAPH_ETL_RAW")
    if not raw:
        pytest.skip("set RISKGRAPH_ETL_RAW to the directory of pinned original files")
    monkeypatch.syspath_prepend(str(ROOT / "db/scripts"))
    from dev03_etl import Capture

    entries = json.loads((ROOT / "data/dev03-sources.json").read_text())
    captures = [Capture(**entry) for entry in entries]
    pages = {}
    for item in captures:
        path = Path(raw) / item.file
        if not path.is_file():
            path = Path(raw) / (item.sha256 + path.suffix)
        assert sha256(path.read_bytes()).hexdigest() == item.sha256
        if path.suffix == ".pdf":
            texts = {i: page.extract_text() for i, page in enumerate(PdfReader(path).pages, 1)}
        else:
            texts = {0: BeautifulSoup(path.read_bytes(), "html.parser").get_text(" ", strip=True)}
        pages[item.source_id] = {page: " ".join(text.split()) for page, text in texts.items()}
    return captures, pages


def edges(rows):
    names = {r["entity_id"]: r["name"] for r in rows["entity"]}
    return Counter((names[r["origin_id"]], r["kind"], names[r["target_id"]]) for r in rows["relation"])


def test_registry_identifiers_do_not_select_a_case_or_relations(originals):
    from dev03_etl import extract

    captures, pages = originals
    renamed = [replace(c, source_id=f"raw-{i}") for i, c in enumerate(captures)]
    renamed_pages = {new.source_id: pages[old.source_id] for new, old in zip(renamed, captures)}
    expected = edges(extract(captures, pages))
    assert expected
    assert edges(extract(renamed, renamed_pages)) == expected


def test_each_extracted_relation_has_an_exact_original_span_and_publication_date(originals):
    from dev03_etl import extract

    captures, pages = originals
    rows = extract(captures, pages)
    documents = {r["document_id"]: r for r in rows["document"]}
    assert len(documents) >= 3
    spans = {r["span_id"]: r for r in rows["span"]}
    for edge in rows["relation"]:
        span = spans[edge["span_id"]]
        document = documents[span["document_id"]]
        for ref in (span, spans[document["date_span_id"]]):
            page = pages[ref["source_id"]][ref["page"]]
            assert sha256(page.encode()).hexdigest() == ref["normalized_sha256"]
            assert page[ref["start_offset"]:ref["end_offset"]] == ref["quote"]
            assert ref["quote"].strip() and ref["location"]
    assert {"2019-03-19", "2023-06-16", "2023-08-18"} <= {d["published_at"] for d in documents.values()}


def test_dart_amendment_removes_the_shareholder_edge_and_keeps_other_edges(originals):
    from dev03_etl import extract

    captures, original = originals
    cover = next(c for c in captures if "eleId=1&" in c.url)
    assert original[cover.source_id][0].count("최대주주") == 1
    changed = {**original, cover.source_id: {0: original[cover.source_id][0].replace("최대주주", "해당 없음")}}
    before = edges(extract(captures, original))
    after = edges(extract(captures, changed))
    assert before - after == {("영풍제지", "HAS_MAJOR_SHAREHOLDER", "대양금속"): 1}
    assert not after - before


def test_renaming_issuer_in_a_filing_changes_the_derived_entities(originals):
    from dev03_etl import extract

    captures, original = originals
    changed = {
        source_id: {page: text.replace("영풍제지", "발행사검증용") for page, text in pages.items()}
        for source_id, pages in original.items()
    }
    actual = edges(extract(captures, changed))
    assert actual[("발행사검증용", "HAS_MAJOR_SHAREHOLDER", "대양금속")] == 1
    assert not any("영풍제지" in name for a, _, b in actual for name in (a, b))


def test_credit_amount_and_negated_risk_follow_the_source_language(originals):
    """Change extracted PDF text only in this parser control, outside the serving corpus."""
    from dev03_etl import extract

    captures, pages = originals
    report = next(c for c in captures if c.file.endswith(".pdf"))
    original = pages[report.source_id][2]
    changed = original.replace("2.4조원까지 확대", "9.7조원까지 확대").replace(
        "상환부담이 동사로 전이될 가능성이 상존하고 있다", "상환부담이 동사로 전이될 가능성이 없다"
    )
    assert "9.7조원까지 확대" in changed and "전이될 가능성이 없다" in changed
    rows = extract(captures, {**pages, report.source_id: {**pages[report.source_id], 2: changed}})
    event = next(row for row in rows["event"] if row["event_type"] == "CREDIT_REVIEW")
    assert json.loads(event["details"])["guarantee_trillion_krw"] == "9.7"
    assert not any(row["kind"] == "MAY_TRANSFER_REPAYMENT_BURDEN" for row in rows["relation"])


def test_bond_round_and_principal_are_read_from_the_original_filing(originals):
    from dev03_etl import extract

    captures, pages = originals
    bond = next(c for c in captures if "kind.krx.co.kr" in c.url)
    original = pages[bond.source_id][0]
    changed = original.replace("사채의 종류 회차 30", "사채의 종류 회차 77").replace(
        "권면총액 (원) 110,000,000,000", "권면총액 (원) 700,000,000"
    )
    assert "회차 77" in changed and "권면총액 (원) 700,000,000" in changed
    rows = extract(captures, {**pages, bond.source_id: {0: changed}})
    event = next(row for row in rows["event"] if row["event_type"] == "BOND_ISSUANCE_DECISION")
    assert json.loads(event["details"]) == {"round": 77, "principal_krw": 700000000}
    assert any("제77회" in target for _, _, target in edges(rows))
