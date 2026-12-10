import pytest

from riskgraph.application.analysis import Analysis, Evidence
from riskgraph.application.workspace import Workspace, eligible_evidence
from riskgraph.domain.case_library import CASES, Case


def item(evidence_id, document_id, title, published_at, company, relation, quote="원문 발췌 문장입니다.", stance="risk"):
    return Evidence(evidence_id, document_id, title, published_at, f"https://example.org/{document_id}", "p. 1",
                    quote, {"c": company}, stance, "a" * 64, 10, 10 + len(quote), relation, 2)


LIBRARY = [
    item("a1", "dA1", "주요사항보고서(전환사채권발행결정)", "2023-01-10", "가나",
         (("가나", "ISSUED", "제1회 전환사채"), ("가나", "ISSUED", "제1회 전환사채"))),
    item("a2", "dA1", "주요사항보고서(전환사채권발행결정)", "2023-01-10", "인수인",
         (("가나", "FILED_DISCLOSURE", "dA1"),), stance="provenance"),
    item("a3", "dA2", "임원" + chr(0x318D) + "주요주주특정증권등소유상황보고서", "2023-02-01", "가나",
         (("가나", "REPORTED_HOLDING", "임원 보고"),)),
    item("a4", "dA3", "[기재정정] 분기보고서 (2023.03)", "2023-03-01", "가나",
         (("가나", "HAS_SOURCE_SECTION", "정정 구간"),)),
    item("a5", "dA4", "분기보고서 (2019.03)", "2023-01-05", "가나", (("가나", "HAS", "숨은 관계"),), quote=""),
    item("b1", "dB1", "주식등의대량보유상황보고서(일반)", "2023-02-15", "다라", (("다라", "PLEDGED", "담보 계약"),)),
    item("b2", "dB2", "타인에대한채무보증결정", "2023-02-20", "다라", (("다라", "GUARANTEED", "보증 대상"),)),
]
ON_THE_DAY, DAY_BEFORE = "2023-03-01", "2023-02-28"
FIXTURE_CASE = Case("RG-TEST", "가나", ("다라",), "000001", "시험 유형", "시험 요약입니다.", ("가나", "전환사채"),
                    "시험 질문은?", ON_THE_DAY, "시험 원문", "https://example.org/case")


class Ports:
    def etl(self):
        return {"status": "ready", "namespace": "fixture", "run_id": "run-1", "document_count": 6, "capture_count": 7}

    def evidence(self):
        return list(LIBRARY)

    def issuers(self):
        return {"다라": ("00000002", "2023-02-28"), "가나": ("00000001", "2023-03-01"), "마바": ("00000003", "2023-03-01")}

    def search(self, company, question, allowed):
        return [], [], False


def workspace(case=FIXTURE_CASE):
    return Workspace(Ports(), cases=(case,))


def test_documents_include_the_as_of_day_and_exclude_the_next_day():
    ids = lambda day: [doc["document_id"] for doc in workspace().company_view("가나", day)["documents"]]
    assert ids(ON_THE_DAY) == ["dA4", "dA1", "dA2", "dA3"]
    assert ids(DAY_BEFORE) == ["dA4", "dA1", "dA2"]


def test_relations_include_the_as_of_day_and_exclude_the_next_day():
    kinds = lambda day: [(r["kind"], r["path_kind"]) for r in workspace().company_view("가나", day)["relations"]]
    assert kinds(ON_THE_DAY) == [("FILED_DISCLOSURE", "provenance"), ("ISSUED", "risk"),
                                 ("REPORTED_HOLDING", "risk"), ("HAS_SOURCE_SECTION", "provenance")]
    assert kinds(DAY_BEFORE) == kinds(ON_THE_DAY)[:3]


def test_evidence_map_and_coverage_follow_the_as_of_day():
    on_day, before = workspace().company_view("가나", ON_THE_DAY), workspace().company_view("가나", DAY_BEFORE)
    assert sorted(on_day["evidence"]) == ["a1", "a2", "a3", "a4"] and sorted(before["evidence"]) == ["a1", "a2", "a3"]
    assert on_day["coverage"] == {"status": "ok", "document_count": 4, "evidence_count": 4,
                                  "relation_count": 4, "risk_relation_count": 2}
    assert before["coverage"]["relation_count"] == 3 and before["coverage"]["document_count"] == 3
    assert max(entry["published_at"] for entry in before["evidence"].values()) <= DAY_BEFORE


def test_view_shape_matches_the_contract():
    view = workspace().company_view("가나", ON_THE_DAY)
    assert set(view) == {"company", "as_of", "snapshot", "coverage", "documents", "relations", "evidence", "notices"}
    assert view["snapshot"] == {"namespace": "fixture", "run_id": "run-1"}
    assert view["documents"][1] == {
        "document_id": "dA1", "title": "주요사항보고서(전환사채권발행결정)", "published_at": "2023-01-10",
        "source_url": "https://example.org/dA1", "evidence_ids": ["a1", "a2"],
        "patterns": [{"code": "cb_issuance", "label": "전환사채 발행 및 조정"}]}
    assert view["relations"][1] == {"from": "가나", "kind": "ISSUED", "to": "제1회 전환사채", "path_kind": "risk",
                                    "stance": "risk", "evidence_id": "a1", "document_id": "dA1", "published_at": "2023-01-10"}
    assert view["evidence"]["a1"] == {**LIBRARY[0].citation(), "stance": "risk"}
    assert view["evidence"]["a1"]["source_span"] == [10, 10 + len(LIBRARY[0].quote)]
    assert view["notices"] == ["검증된 시세 데이터는 아직 연동되지 않았습니다."]


def test_empty_quotes_and_other_companies_never_appear():
    view = workspace().company_view("가나", ON_THE_DAY)
    assert "a5" not in view["evidence"] and all(entry["quote"] for entry in view["evidence"].values())
    assert all(r["evidence_id"] != "a5" for r in view["relations"])
    assert view["documents"][0]["document_id"] == "dA4" and view["documents"][0]["evidence_ids"] == []
    text = str(view)
    assert "dB1" not in text and "dB2" not in text and "다라" not in text


def test_nothing_eligible_is_reported_as_no_evidence_with_empty_lists():
    view = workspace().company_view("가나", "2023-01-04")
    assert view["coverage"] == {"status": "no_evidence", "document_count": 0, "evidence_count": 0,
                                "relation_count": 0, "risk_relation_count": 0}
    assert view["documents"] == [] and view["relations"] == [] and view["evidence"] == {}


@pytest.mark.parametrize("company", ["가나", "다라", "마바"])
@pytest.mark.parametrize("as_of", ["2023-01-04", "2023-01-05", "2023-01-10", "2023-02-15", DAY_BEFORE, ON_THE_DAY])
def test_documents_equal_the_analysis_candidate_documents(company, as_of):
    expected = Analysis(Ports()).analyze(company, as_of, "질문")["coverage"]["evidence"]
    view = workspace().company_view(company, as_of)
    assert sorted(doc["document_id"] for doc in view["documents"]) == expected["candidate_document_ids"]
    documents, eligible = eligible_evidence(LIBRARY, company, as_of)
    assert sorted(documents) == expected["candidate_document_ids"] and len(eligible) == expected["eligible"]
    assert view["coverage"]["evidence_count"] == expected["available"]


def test_screener_rows_and_counts_follow_the_as_of_day():
    on_day, before = workspace().screener(ON_THE_DAY, [], 1), workspace().screener(DAY_BEFORE, None, 1)
    assert [(row["company"], row["matched_count"], row["latest_matched_at"], row["document_count"])
            for row in on_day["rows"]] == [("가나", 3, "2023-03-01", 4), ("다라", 2, "2023-02-20", 2)]
    assert [(row["company"], row["matched_count"], row["latest_matched_at"], row["document_count"])
            for row in before["rows"]] == [("다라", 2, "2023-02-20", 2), ("가나", 2, "2023-02-01", 3)]
    assert on_day["universe"] == {"company_count": 3, "document_count": 6,
                                  "first_published_at": "2023-01-05", "last_published_at": "2023-03-01",
                                  "index": None}
    assert before["universe"]["document_count"] == 5 and before["universe"]["last_published_at"] == "2023-02-20"
    assert on_day["rows"][0]["dart_corp_code"] == "00000001"
    assert len(on_day["patterns"]) == 9 and len(on_day["selected"]) == 9 and on_day["min_matches"] == 1


def test_company_without_eligible_documents_is_insufficient_and_never_a_row():
    early = workspace().screener("2023-01-31", [], 0)
    assert early["insufficient"] == [{"company": "다라", "dart_corp_code": "00000002", "reason": "no_documents"},
                                     {"company": "마바", "dart_corp_code": "00000003", "reason": "no_documents"}]
    assert [row["company"] for row in early["rows"]] == ["가나"]
    assert "위법" in early["disclaimer"]


def test_screener_selected_subset_min_matches_and_unknown_codes():
    subset = workspace().screener(ON_THE_DAY, ["correction", "block_holding"], 1)
    assert subset["selected"] == ["block_holding", "correction"]
    assert [(row["company"], row["matched_count"]) for row in subset["rows"]] == [("가나", 1), ("다라", 1)]
    assert [row["company"] for row in workspace().screener(ON_THE_DAY, [], 3)["rows"]] == ["가나"]
    with pytest.raises(ValueError):
        workspace().screener(ON_THE_DAY, ["cb_issuance", "made_up"], 1)


def test_case_counts_follow_the_benchmark_day():
    from dataclasses import replace
    on_day, = workspace().cases()["cases"]
    before, = workspace(replace(FIXTURE_CASE, benchmark_as_of=DAY_BEFORE)).cases()["cases"]
    assert on_day["document_count"] == 4 and before["document_count"] == 3
    assert on_day["patterns"] == [{"code": "cb_issuance", "label": "전환사채 발행 및 조정", "count": 1},
                                  {"code": "insider_holdings", "label": "임원 및 주요주주 지분 보고", "count": 1},
                                  {"code": "correction", "label": "정정공시", "count": 1}]
    assert [pattern["code"] for pattern in before["patterns"]] == ["cb_issuance", "insider_holdings"]
    assert on_day["related_companies"] == ["다라"] and on_day["relation_chain"] == ["가나", "전환사채"]
    assert set(on_day) == {"case_id", "company", "related_companies", "stock_code", "risk_type", "summary",
                           "relation_chain", "question", "benchmark_as_of", "source_title", "source_url",
                           "document_count", "patterns"}
    assert workspace().cases()["notice"]


def test_companies_list_case_companies_first_then_the_rest_sorted():
    listing = Workspace(Ports(), cases=(FIXTURE_CASE,)).companies()
    assert listing["snapshot"] == Ports().etl()
    assert [entry["name"] for entry in listing["companies"]] == ["가나", "다라", "마바"]
    assert listing["companies"][0] == {"name": "가나", "dart_corp_code": "00000001", "stock_code": "000001",
                                       "default_as_of": "2023-03-01", "default_question": "시험 질문은?", "case_id": "RG-TEST"}
    assert listing["companies"][1] == {"name": "다라", "dart_corp_code": "00000002", "stock_code": None,
                                       "default_as_of": "2023-02-28", "default_question": None, "case_id": None}


def test_verified_case_library_matches_the_product_requirements():
    assert [(case.case_id, case.company, case.stock_code, case.benchmark_as_of, case.related_companies) for case in CASES] == [
        ("RG-CASE-01", "신라젠", "215600", "2019-07-10", ()), ("RG-CASE-02", "태영건설", "009410", "2023-06-30", ()),
        ("RG-CASE-03", "영풍제지", "006740", "2023-08-31", ("대양금속",))]
    assert [case.risk_type for case in CASES] == ["조건부 채무 및 임상 위험", "우발채무 및 유동성 위험", "담보 노출 및 지배구조 위험"]
    for case in CASES:
        text = " ".join((case.summary, case.question, case.source_title, case.risk_type, *case.relation_chain))
        assert not set(text) & set(map(chr, (0x2014, 0x00B7, 0x318D, 0x30FB))) and case.source_url.startswith("https://")


INDEX = {
    "source": "시험 목록", "period_start": "2023-02-20", "period_end": "2023-03-03",
    "markets": {"K": "코스닥"}, "disclosure_types": {"B": "주요사항보고"},
    "fetched_at": "2026-12-10T08:00:00+00:00", "queries": [{"complete": True}], "row_count": 5,
    "rows": [
        ["00000001", "가나", "000001", "K", "주요사항보고서(전환사채권발행결정)", "20230301000001", "2023-03-01"],
        ["00000009", "사아", "000009", "K", "주식등의대량보유상황보고서(일반)", "20230301000002", "2023-03-01"],
        ["00000009", "사아", "000009", "K", "금전대여결정", "20230302000003", "2023-03-02"],
        ["00000008", "자차", "", "K", "타인에대한채무보증결정", "20230228000004", "2023-02-28"],
        ["00000007", "카타", "000007", "K", "분기보고서 (2023.03)", "20230228000005", "2023-02-28"],
    ],
}


class MarketPorts(Ports):
    def disclosure_index(self):
        return INDEX


def market(as_of, min_matches=1, **options):
    return Workspace(MarketPorts(), cases=(FIXTURE_CASE,)).screener(as_of, None, min_matches, scope="market", **options)


def test_market_scope_includes_filings_on_the_day_and_excludes_the_next_day():
    on_day = market("2023-03-01")
    assert [(row["company"], row["matched_count"]) for row in on_day["rows"]] == [("가나", 1), ("사아", 1), ("자차", 1)]
    assert all(document["published_at"] <= "2023-03-01"
               for row in on_day["rows"] for match in row["matched"] for document in match["documents"])
    assert on_day["universe"]["document_count"] == 4
    next_day = market("2023-03-02")
    assert next(row for row in next_day["rows"] if row["company"] == "사아")["matched_count"] == 2


def test_market_scope_marks_which_companies_have_a_verified_workspace():
    rows = {row["company"]: row for row in market("2023-03-02")["rows"]}
    assert rows["가나"]["workspace"] is True and rows["사아"]["workspace"] is False
    assert rows["사아"]["market"] == "코스닥" and rows["자차"]["stock_code"] is None
    document = rows["사아"]["matched"][0]["documents"][0]
    assert document["source_url"] == "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + document["document_id"][5:]


def test_market_scope_reports_its_universe_and_collection_window():
    result = market("2023-03-02")
    assert result["scope"] == "market" and result["insufficient"] == []
    assert result["universe"]["company_count"] == 4 and result["universe"]["document_count"] == 5
    assert result["universe"]["index"]["period_start"] == "2023-02-20"
    assert result["universe"]["index"]["complete"] is True and result["universe"]["index"]["markets"] == ["코스닥"]


def test_market_scope_caps_rows_and_reports_the_total():
    result = market("2023-03-02", limit=2)
    assert len(result["rows"]) == 2 and result["total_rows"] == 3 and result["row_limit"] == 2


def test_market_scope_before_the_collection_window_returns_no_rows_and_a_notice():
    result = market("2023-02-19")
    assert result["rows"] == [] and result["universe"]["document_count"] == 0 and result["notices"]


def test_verified_scope_keeps_its_rows_and_never_reads_the_index():
    result = workspace().screener(ON_THE_DAY, None, 1)
    assert result["scope"] == "verified" and result["universe"]["index"] is None
    assert result["rows"] and all(row["workspace"] for row in result["rows"])
    assert result["total_rows"] == len(result["rows"])
