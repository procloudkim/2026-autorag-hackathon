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
