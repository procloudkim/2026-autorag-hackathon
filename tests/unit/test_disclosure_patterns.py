import pytest

from riskgraph.domain.disclosure_patterns import PATTERNS, classify, screen


@pytest.mark.parametrize("title, expected", [
    ("주요사항보고서(전환사채권발행결정)", ("cb_issuance",)),
    ("임원" + chr(0x318D) + "주요주주특정증권등소유상황보고서", ("insider_holdings",)),
    ("임원" + chr(0x00B7) + "주요주주 특정증권등 소유상황보고서", ("insider_holdings",)),
    ("[기재정정] 분기보고서 (2023.03)", ("correction",)),
    ("분기보고서 (2019.03)", ()),
    ("[기재정정]주요사항보고서(전환사채권발행결정)", ("cb_issuance", "correction")),
    ("전환가액의 조정", ("cb_issuance",)),
    ("주식등의대량보유상황보고서(일반)", ("block_holding",)),
    ("타인에대한채무보증결정", ("debt_guarantee",)),
    ("신라젠 제30회 전환사채 발행결정", ("cb_issuance",)),
    ("대양금속의 영풍제지 주식등 대량보유상황보고서", ("block_holding",)),
])
def test_classify_matches_official_titles_in_allowlist_order(title, expected):
    assert classify(title) == expected


def test_allowlist_has_the_nine_contract_codes_in_order():
    assert [pattern.code for pattern in PATTERNS] == [
        "cb_issuance", "insider_holdings", "major_shareholder_change", "block_holding", "debt_guarantee",
        "lending", "short_term_borrowing", "correction", "board_change",
    ]
    assert all(pattern.label and pattern.description for pattern in PATTERNS)


def document(document_id, title, published_at):
    return {"document_id": document_id, "title": title, "published_at": published_at,
            "source_url": f"https://example.org/{document_id}"}


FILINGS = {
    "가나": [document("a1", "주식등의대량보유상황보고서(일반)", "2023-01-01"),
             document("a2", "주식등의대량보유상황보고서(약식)", "2023-01-09"),
             document("a3", "주식등의대량보유상황보고서(일반)", "2023-01-05")],
    "다라": [document("b1", "금전대여결정", "2023-01-02"), document("b2", "타인에대한채무보증결정", "2023-01-03")],
    "마바": [document("c1", "금전대여결정", "2023-01-08"), document("c2", "단기차입금증가결정", "2023-01-03")],
    "사아": [document("d1", "분기보고서 (2019.03)", "2023-01-04")],
}
ALL = tuple(pattern.code for pattern in PATTERNS)


def test_matched_count_is_the_number_of_distinct_patterns_not_documents():
    row = next(row for row in screen(FILINGS, ALL, 1) if row["company"] == "가나")
    assert row["matched_count"] == 1 and row["document_count"] == 3
    assert row["matched"][0]["code"] == "block_holding" and row["matched"][0]["count"] == 3
    assert row["matched"][0]["latest_published_at"] == "2023-01-09"
    assert [doc["document_id"] for doc in row["matched"][0]["documents"]] == ["a2", "a3", "a1"]


def test_rows_sort_by_distinct_count_then_latest_date_then_company():
    assert [row["company"] for row in screen(FILINGS, ALL, 1)] == ["마바", "다라", "가나"]
    tie = {"하": FILINGS["다라"], "가": FILINGS["다라"]}
    assert [row["company"] for row in screen(tie, ALL, 1)] == ["가", "하"]


def test_min_matches_filters_rows_and_zero_keeps_unmatched_companies():
    assert [row["company"] for row in screen(FILINGS, ALL, 2)] == ["마바", "다라"]
    zero = screen(FILINGS, ALL, 0)
    assert [row["company"] for row in zero] == ["마바", "다라", "가나", "사아"]
    assert zero[-1]["matched_count"] == 0 and zero[-1]["latest_matched_at"] is None and zero[-1]["matched"] == []


def test_only_selected_patterns_are_counted():
    rows = screen(FILINGS, ("lending",), 1)
    assert [(row["company"], row["matched_count"], row["latest_matched_at"]) for row in rows] == [
        ("마바", 1, "2023-01-08"), ("다라", 1, "2023-01-02")]
    assert all([match["code"] for match in row["matched"]] == ["lending"] for row in rows)
