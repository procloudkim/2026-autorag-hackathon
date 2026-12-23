from decimal import Decimal

import pytest

from riskgraph.application.fact_lookup import answer, as_of


def stored(document_id, form, value, base_form=None):
    return {"document_id": document_id, "form": form, "base_form": base_form or form, "value_text": value}


def port(rows):
    calls = []

    def read(**arguments):
        calls.append(arguments)
        return rows

    return read, calls


def cell(doc, table, row, label, value, column=None):
    return {"document_id": doc, "table_no": table, "row_no": row, "item_path": "" if column else label,
            "row_key": label if column else None, "column_name": column, "value_text": value}


def test_a_disputed_prior_payment_day_does_not_suppress_the_new_terms_or_either_rate():
    previous, current = [], []
    for row, (label, old, before, new) in enumerate([
        ("이자지급방법", "매 분기 10일", "매 분기 8일", "매월 10일"),
        ("원금상환방법", "112%", "112%", "100%"),
        ("조기상환수익률", "5%", "5%", "6%"),
    ]):
        previous.append(cell("A", 1, row, label, old))
        current.extend([cell("B", 2, row, label, before, "정 정 전"), cell("B", 2, row, label, new, "정 정 후"),
                        cell("B", 3, row, label, new)])

    def read(**query):
        return [dict(f, base_form="전환사채권발행결정", current_cells=current, previous_cells=previous)
                for f in current if f["item_path"] == query["item"]]

    payment, redemption, early = [as_of(read, "가나", item["item_path"], "2022-11-10")[0] for item in previous]
    assert [item["decision"] for item in (payment, redemption, early)] == ["supported"] * 3
    assert payment["value_text"] == "매월 10일" and payment["check_note"] is None
    prior, after = payment["comparisons"]
    assert prior["decision"] == "abstain" and "정정전" in prior["reason"]
    assert prior["body"] == previous[0] and prior["statement"] == current[0]
    assert after["decision"] == "supported" and after["body"] == current[2]
    assert all(c["decision"] == "supported" for f in (redemption, early) for c in f["comparisons"])
    assert "current_cells" not in payment and "previous_cells" not in payment


@pytest.mark.parametrize("positions", [[1, 3], [2, 3], [1, 2, 2, 3], [1, 2, 3, 5]])
def test_a_missing_or_repeated_component_never_yields_a_partial_sum(positions):
    parts = [dict(cell("B", 1, n, str(n), "5", "주식등의 수"), value_number=Decimal(5)) for n in positions]
    total = dict(cell("B", 1, 4, "합계(주식등의 수)", "15"), base_form="계약", value_number=Decimal(15), current_cells=parts)
    result, = as_of(port([total])[0], "가나", total["item_path"], "2023-08-31")
    assert result["decision"] == "qualified" and result["value_text"] == "15"
    assert not result.get("parts") and result.get("sum") is None and "행" in result["check_note"]


@pytest.mark.parametrize("label,statement,body,rate", [
    ("7. 원금상환방법", "만기보장수익율 : 112.0000%", "만기까지 보유한 사채 원금은 전자등록금액의 112%에 해당하는 금액을 일시 상환한다.", 112),
    ("9-1. 옵션에 관한 사항", "가. 조기상환청구권(Put Option)에 관한 사항- 조기상환수익율 연 5.0%",
     "사채의 조기상환수익률 연 5%를 적용한다. 매도청구권은 30%다.", 5),
    ("9-1. 옵션에 관한 사항", "조기상환수익률 연 5%", "조기상환수익률 연 6%, 매도청구권 5%", None),
    ("9-1. 옵션에 관한 사항", "조기상환수익률 연 5%", "조기상환수익률 연 5% 또는 조기상환수익률 연 6%", None),
    ("7. 원금상환방법", "만기보장수익률 100%", "만기 원금의 90% 상환, 청구비율 100%", None),
], ids=["maturity", "early", "different-basis", "ambiguous", "other-rate"])
def test_only_the_same_rate_under_the_same_terms_is_corroborated(label, statement, body, rate):
    from riskgraph.domain.fact_checks import qualify

    written = cell("B", 2, 4, label, body)
    revision = cell("B", 1, 2, label, statement, "정정후")
    result = qualify(dict(written, current_cells=[written, revision]))
    assert result["decision"] == ("supported" if rate is not None else "abstain")
    assert result["comparisons"][0].get("rate_percent") == rate


def test_a_correction_must_distinguish_duplicate_item_labels_or_hold_that_interpretation():
    from riskgraph.domain.fact_checks import qualify

    first = cell("B", 2, 1, "보증 > 지급일", "2023-01-20")
    second = cell("B", 3, 1, "이자 > 지급일", "2023-01-25")
    change = cell("B", 1, 1, "보증 > 지급일", "2023-01-22", "정정후")
    scope = [first, second, change]
    affected = qualify(dict(first, current_cells=scope))
    independent = qualify(dict(second, current_cells=scope))
    assert affected["decision"] == "abstain" and affected["comparisons"][0]["body"] == first
    assert independent["decision"] == "supported" and not independent["comparisons"]
    scope[2] = dict(change, row_key="지급일")
    for candidate in (first, second):
        result = qualify(dict(candidate, current_cells=scope))
        assert result["decision"] == "abstain" and "특정" in result["check_note"]
        assert result["comparisons"][0]["body"] is None


def test_a_disputed_exchange_rate_holds_its_conversion_and_keeps_both_disclosures():
    entry = {"base_form": "채무보증", "item_path": "환율", "row_key": None, "column_name": None}
    statement = cell("B", 1, 2, "환율", "적용 환율 EUR = 1,466.72원", "정정후")
    written = cell("B", 2, 3, "환율", "적용 환율 EUR = 1,446.72원")
    facts, _ = port([dict(written, base_form="채무보증", current_cells=[statement, written])])
    [(_, [result])] = answer(port([entry])[0], facts, "가나", "보증 적용 환율은?", "2023-08-24")
    assert result["decision"] == "abstain" and "환산액" in result["check_note"]
    assert result["comparisons"][0]["statement"] == statement and result["comparisons"][0]["body"] == written


def test_an_unresolved_note_is_not_its_own_proof():
    from riskgraph.domain.fact_checks import qualify

    revision = cell("B", 1, 3, "원금상환방법", "<정정후 2.> 참조", "정정후")
    body = cell("B", 2, 1, "원금상환방법", "<정정후 2.> 참조")
    result = qualify(dict(body, current_cells=[revision, body]))
    assert result["decision"] == "abstain" and "주석" in result["check_note"]


def test_a_state_form_answers_from_its_newest_report_only_even_when_that_is_a_correction():
    newest_first = [stored("B", "[기재정정]주식등의대량보유상황보고서(일반)", "13,256,667", "주식등의대량보유상황보고서(일반)"),
                    stored("A", "주식등의대량보유상황보고서(일반)", "12,791,667")]
    read, calls = port([dict(report, reporter="가법인") for report in newest_first])
    assert [fact["value_text"] for fact in as_of(read, "가나", "합계(주식등의 수)", "2023-08-31")] == ["13,256,667"]
    assert calls == [{"company": "가나", "item": "합계(주식등의 수)", "day": "2023-08-31", "form": None, "row_key": None, "column": None}]


def test_an_event_form_answers_with_every_standing_filing():
    read, _ = port([stored("B", "타인에대한채무보증결정", "20"), stored("A", "타인에대한채무보증결정", "10")])
    assert [fact["value_text"] for fact in as_of(read, "가나", "자기자본대비(%)", "2023-08-31")] == ["20", "10"]


def test_a_missing_item_in_the_latest_report_never_resurrects_an_earlier_report():
    form = "주식등의대량보유상황보고서(일반)"
    read, _ = port([dict(stored("D", form, None), reporter="첫회사", item_path=None),
                    dict(stored("C", form, "20"), reporter="둘째회사", item_path="주식수"),
                    dict(stored("B", form, "10"), reporter="첫회사", item_path="주식수"),
                    dict(stored("A", "주식양도결정", "5"), item_path="주식수")])
    assert [r["document_id"] for r in as_of(read, "가나", "주식수", "2023-08-31")] == ["C", "A"]


def test_an_unidentified_new_reporter_prevents_confirming_older_state_for_that_issuer_only():
    form = "주식등의대량보유상황보고서(일반)"
    read, _ = port([dict(stored("D", form, "8"), corp_code="1", reporter=None),
                    dict(stored("C", form, "5"), corp_code="1", reporter="가법인"),
                    dict(stored("B", form, "7"), corp_code="2", reporter="가법인")])
    unclear, earlier, other = as_of(read, "가나", "주식수", "2023-08-31")
    for candidate in (unclear, earlier):
        assert candidate["decision"] == "abstain" and "보고자" in candidate["check_note"]
    assert other["decision"] == "supported"


def test_nothing_public_yet_is_an_empty_answer():
    assert as_of(port([])[0], "가나", "자기자본대비(%)", "2019-01-01") == []


def test_a_question_is_connected_within_the_catalog_and_values_come_from_the_store():
    entry = {"base_form": "타인에대한채무보증결정", "item_path": "4. 채무보증내역 > 채무보증금액(원)", "row_key": None, "column_name": None}
    catalog, asked = port([entry])
    facts, looked = port([stored("A", "타인에대한채무보증결정", "360,000,000,000")])
    found = answer(catalog, facts, "가나", "가나의 채무보증금액은 얼마인가요?", "2023-08-31")
    assert found == [(entry, [dict(facts()[0], decision="supported", check_note=None, comparisons=[])])]
    assert asked == [{"company": "가나", "day": "2023-08-31"}]
    assert looked[0]["item"] == entry["item_path"] and looked[0]["form"] == entry["base_form"]
    assert answer(catalog, facts, "가나", "오늘 날씨", "2023-08-31") == []


def test_a_selected_labelled_cell_does_not_include_its_groups_other_columns():
    entry = {"base_form": "보증결정", "item_path": "채무보증금액", "row_key": None, "column_name": None}
    catalog, _ = port([entry])
    facts, _ = port([dict(stored("A", "보증결정", "5"), row_key=None, column_name=None),
                     dict(stored("A", "보증결정", "1"), row_key="구분", column_name="과거금액")])
    [(chosen, rows)] = answer(catalog, facts, "가나", "채무보증금액", "2023-08-31")
    assert chosen == entry and [row["value_text"] for row in rows] == ["5"]


def test_a_chooser_picks_one_item_from_a_wider_shortlist_and_may_decline():
    entries = [{"base_form": "타인에대한채무보증결정", "item_path": f"4. 채무보증내역 > 채무보증금액 {n}", "row_key": None, "column_name": None}
               for n in range(5)]
    catalog, _ = port(entries)
    facts, looked = port([stored("A", "타인에대한채무보증결정", "360")])
    offered = []

    def second(question, candidates):
        offered.append((question, len(candidates)))
        return 1

    found = answer(catalog, facts, "가나", "채무보증금액은?", "2023-08-31", choose=second)
    assert offered == [("채무보증금액은?", 5)] and len(found) == 1 and looked[0]["item"] == found[0][0]["item_path"]
    assert answer(catalog, facts, "가나", "채무보증금액은?", "2023-08-31", choose=lambda question, candidates: None) == []
