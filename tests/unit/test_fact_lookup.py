from decimal import Decimal

import pytest

from riskgraph.application.fact_lookup import SHOWN, answer, as_of, lookup, pledged_total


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


@pytest.mark.parametrize("name", ["가나기술", "가나기술(주)", "주식회사 가나기술", "㈜가나기술"])
def test_the_name_of_the_chosen_company_does_not_pull_the_rows_that_carry_it(name):
    asked, named = ({"base_form": "공개매수신고서", "item_path": "", "row_key": key, "column_name": column}
                    for key, column in (("임원", "보유 수량"), ("가나기술(주) 가나기술 기명식", "비고")))
    for company in ("가나기술", "가나기술(주)"):
        (entry, _), *_ = answer(port([named, asked])[0], port([])[0], company, f"{name} 임원은 주식을 얼마나 보유하나요?", "2023-08-31")
        assert entry == asked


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


FORM = "주식등의대량보유상황보고서(일반)"
WHOLE = "나법인이 담보로 맡긴 가나 주식은 모두 몇 주인가요?"


def pledge_report(document_id, day, shares, written, holder="주식회사 나법인", kinds=None):
    """One holder's report as the store returns it: a contract table with its written total."""
    cells = [dict(cell(document_id, 1, n, str(n), text, column), value_number=number)
             for n, count in enumerate(shares, 1) for column, text, number in [
                 ("주식등의 수", f"{count:,}", Decimal(count)), ("계약의 종류", (kinds or {}).get(n, "근질권설정"), None)]]
    total = dict(cell(document_id, 1, len(shares) + 1, "합계(주식등의 수)", f"{written:,}"), value_number=Decimal(written))
    return [dict(c, company="가나", corp_code="1", form=FORM, base_form=FORM, reporter=holder, published_at=day,
                 source_url=f"https://example.org/{document_id}", current_cells=[*cells, total]) for c in [*cells, total]]


def store(*reports):
    """Both ports over the same rows, newest first, with the filters the SQL applies."""
    rows = [row for report in reports for row in report]
    keys = ("base_form", "item_path", "row_key", "column_name")

    def catalog(company, day):
        return [{key: row[key] for key in keys} for row in rows if row["published_at"] <= day]

    def standing_facts(company, item, day, form, row_key, column):
        return [row for row in rows if row["published_at"] <= day and row["item_path"] == item and row["base_form"] == form
                and column in (None, row["column_name"])]

    return catalog, standing_facts


JULY, AUGUST = pledge_report("A", "2023-07-06", [800, 200], 1000), pledge_report("B", "2023-08-18", [800, 200, 50], 1050)


def with_total(**changes):
    """The July report with another written total."""
    return [dict(row, **changes) if row["row_key"] is None else row for row in JULY]


def test_the_pledged_total_comes_from_the_report_standing_on_the_day():
    before, after = [pledged_total(*store(AUGUST, JULY), "가나", WHOLE, day, {"A", "B"}) for day in ("2023-08-17", "2023-08-18")]
    assert before == {"status": "answered", "value": "1,000", "row_sum": "1,000", "contracts": 2, "decision": "supported",
                      "holder": "주식회사 나법인", "document_id": "A", "title": FORM, "published_at": "2023-07-06",
                      "source_url": "https://example.org/A"}
    assert (after["document_id"], after["value"], after["contracts"], after["published_at"]) == ("B", "1,050", 3, "2023-08-18")


def test_a_written_total_that_differs_from_its_rows_keeps_both_numbers():
    found = pledged_total(*store(pledge_report("A", "2023-07-25", [800, 210], 1000)), "가나", WHOLE, "2023-08-21", {"A"})
    assert (found["decision"], found["value"], found["row_sum"]) == ("qualified", "1,000", "1,010")


def test_a_total_whose_rows_are_incomplete_is_shown_without_a_sum():
    report = [row for row in pledge_report("A", "2023-07-25", [800, 200], 1000)]
    for row in report:
        row["current_cells"] = [c for c in row["current_cells"] if (c["row_no"], c["column_name"]) != (1, "주식등의 수")]
    found = pledged_total(*store(report), "가나", WHOLE, "2023-08-21", {"A"})
    assert (found["decision"], found["value"], found["row_sum"]) == ("qualified", "1,000", None)


@pytest.mark.parametrize("reports,question,citable", [
    ([JULY], WHOLE, {"B"}),
    ([JULY, pledge_report("C", "2023-07-07", [5], 5, holder="다법인")], WHOLE, {"A", "C"}),
    ([pledge_report("A", "2023-07-06", [800, 200], 1000, kinds={2: "주식매매계약"})], WHOLE, {"A"}),
    ([pledge_report("A", "2023-07-06", [800, 200], 1000, holder=None)], WHOLE, {"A"}),
    ([[dict(row, base_form="주식담보제공계약체결", reporter=None) for row in JULY]], WHOLE, {"A"}),
    ([with_total(value_text="1,00", value_number=None)], WHOLE, {"A"}), ([with_total(value_text="-", value_number=None)], WHOLE, {"A"}),
    ([with_total(scope_note="정정 전후를 구분할 수 없습니다.")], WHOLE, {"A"}),
    ([[row for row in JULY if row["column_name"] != "계약의 종류"]], WHOLE, {"A"}),
    ([JULY], "대구은행에 담보로 맡긴 가나 주식은 모두 몇 주인가요?", {"A"}),
], ids=["cannot-cite", "two-holders", "not-a-pledge", "unknown-holder", "event-without-holder", "unreadable-total", "empty-total",
        "doubtful-total", "no-contract-kind", "narrowed"])
def test_a_total_that_is_not_certain_is_withheld(reports, question, citable):
    assert pledged_total(*store(*reports), "가나", question, "2023-08-31", citable) == {"status": "undecided"}


@pytest.mark.parametrize("reports", [
    [], [AUGUST], [with_total(item_path="총합계(주식등의 수)")], [with_total(row_key="9")],
], ids=["no-report", "published-later", "another-label", "one-row"])
def test_a_company_without_a_stored_total_is_told_apart_from_an_unclear_question(reports):
    assert pledged_total(*store(*reports), "가나", WHOLE, "2023-08-17", {"A", "B"}) == {"status": "not_stored"}


def test_another_table_of_the_same_filing_is_not_counted():
    other = [dict(row, table_no=2) for row in pledge_report("A", "2023-07-06", [5], 5, kinds={1: "주식매매계약"}) if row["row_key"]]
    assert pledged_total(*store(JULY, other), "가나", WHOLE, "2023-08-31", {"A"})["contracts"] == 2


def test_no_total_is_given_for_a_day_after_the_last_collected_report():
    until, after = [pledged_total(*store(JULY), "가나", WHOLE, day, {"A"}) for day in ("2023-08-31", "2023-09-01")]
    assert until["status"] == "answered" and after == {"status": "not_collected", "until": "2023-08-31"}
    # Another date would not help these two, so they keep their own reason.
    assert pledged_total(*store(), "가나", WHOLE, "2023-09-01", {"A"}) == {"status": "not_stored"}
    assert pledged_total(*store(JULY), "가나", "대구은행에 맡긴 담보 주식은 모두 몇 주인가요?", "2023-09-01", {"A"}) == {"status": "undecided"}


def test_the_largest_shareholder_is_the_holder_only_when_the_same_filing_says_so():
    question = "최대주주가 담보로 맡긴 가나 주식은 모두 몇 주인가요?"
    statuses = [pledged_total(*store(JULY), "가나", question, "2023-08-31", {"A"}, stated)["status"]
                for stated in ({("A", "나법인")}, {("B", "나법인")}, {("A", "다법인")}, set())]
    assert statuses == ["answered", "undecided", "undecided", "undecided"]
    on_the_number_screen = [lookup(*store(JULY), "가나", question, "2023-08-31", largest_holders=stated)["pledged_total"]["status"]
                            for stated in ({("A", "나법인")}, ())]
    assert on_the_number_screen == ["answered", "undecided"]


def test_a_question_about_a_lien_needs_a_table_of_liens():
    question = "근질권이 설정된 가나 주식은 모두 몇 주인가요?"
    loans = pledge_report("A", "2023-07-06", [800, 200], 1000, kinds={1: "주식담보계약", 2: "주식담보계약"})
    assert [pledged_total(*store(report), "가나", question, "2023-08-31", {"A"})["status"] for report in (JULY, loans)] == ["answered", "undecided"]


def test_company_marks_in_the_question_do_not_hide_the_names():
    question = "주식회사 나법인이 담보로 맡긴 ㈜가나 주식은 모두 몇 주인가요?"
    assert pledged_total(*store(JULY), "가나", question, "2023-08-31", {"A"})["value"] == "1,000"


def test_a_part_of_the_pledge_is_left_to_the_evidence_cards():
    assert pledged_total(*store(JULY), "가나", "대구은행에 담보로 맡긴 가나 주식은 몇 주인가요?", "2023-08-31", {"A"}) is None


def test_a_question_about_something_else_never_opens_the_store():
    def closed(**_):
        raise AssertionError("not asked")

    assert pledged_total(closed, closed, "가나", "가나의 발행주식 총수는 몇 주인가요?", "2023-08-31", {"A"}) is None


GUARANTEE = "타인에대한채무보증결정"


def guarantee(document_id, day, item, text, number=None, **more):
    return dict(cell(document_id, 0, 1, item, text), company="가나", value_number=number, base_form=GUARANTEE, form=GUARANTEE, reporter=None,
                published_at=day, source_url=f"https://example.org/{document_id}", current_cells=[], has_number=number is not None, **more)


def test_the_screen_gets_the_closest_items_with_every_filing_that_states_them():
    amount = "4. 채무보증내역 > 채무보증&cr금액(원)"
    rows = [guarantee("B", "2023-08-20", amount, "7,000", Decimal(7000)), guarantee("A", "2023-08-10", amount, "5,000", Decimal(5000)),
            guarantee("A", "2023-08-10", amount, "5,000", Decimal(5000)), guarantee("A", "2023-08-10", "2. 채권자", "나은행")]
    catalog, facts = store(rows)
    found = lookup(catalog, facts, "가나", "채무보증금액은 얼마인가요?", "2023-08-31")
    first = found["items"][0]
    assert found["pledged_total"] is None and (first["form"], first["item"]) == (GUARANTEE, "4. 채무보증내역 > 채무보증 금액(원)")
    assert first["count"] == 2 and first["values"] == [
        {"value": "7,000", "company": "가나", "published_at": "2023-08-20", "title": GUARANTEE, "source_url": "https://example.org/B",
         "held": False, "note": None, "named_by_model": False},
        {"value": "5,000", "company": "가나", "published_at": "2023-08-10", "title": GUARANTEE, "source_url": "https://example.org/A",
         "held": False, "note": None, "named_by_model": False}]
    assert [value["value"] for value in lookup(catalog, facts, "가나", "채무보증금액은 얼마인가요?", "2023-08-19")["items"][0]["values"]] == ["5,000"]


def test_a_name_that_a_model_pointed_at_is_told_apart():
    rows = [guarantee("A", "2023-08-10", "채무보증금액", "5,000", Decimal(5000), origin="proposal")]
    assert lookup(*store(rows), "가나", "채무보증금액은 얼마인가요?", "2023-08-31")["items"][0]["values"][0]["named_by_model"]


def test_the_screen_shows_only_the_closest_few_items():
    rows = [guarantee("A", "2023-08-10", f"{number}. 채무보증금액", "5", Decimal(5)) for number in range(SHOWN + 2)]
    assert len(lookup(*store(rows), "가나", "채무보증금액", "2023-08-31")["items"]) == SHOWN


def test_the_screen_says_whether_the_meaning_of_the_names_was_compared():
    rows = [guarantee("A", "2023-08-10", "채무보증금액", "5,000", Decimal(5000)), guarantee("A", "2023-08-10", "영업이익", "70", Decimal(70))]
    asked = []

    def near(question, names):
        asked.append(question)
        return [float(name.endswith("영업이익")) for name in names]

    found = lookup(*store(rows), "가나", "가나는 장사로 얼마를 남겼나요?", "2023-08-31", near)
    assert found["by_meaning"] and found["items"][0]["item"] == "영업이익"
    assert "가나" not in asked[0]  # every item is the company's own
    assert not lookup(*store(rows), "가나", "채무보증금액은 얼마인가요?", "2023-08-31", lambda question, names: None)["by_meaning"]
    assert not lookup(*store(rows), "가나", "채무보증금액은 얼마인가요?", "2023-08-31")["by_meaning"]


def test_the_line_break_code_of_the_filing_is_not_shown():
    rows = [guarantee("A", "2023-08-10", "2. 채권자", "나은행&cr(본점)")]
    assert lookup(*store(rows), "가나", "채권자는?", "2023-08-31")["items"][0]["values"][0]["value"] == "나은행 (본점)"


def test_a_question_about_the_whole_pledge_never_gets_single_contracts_instead():
    found = lookup(*store(AUGUST, JULY), "가나", WHOLE, "2023-08-31")
    assert found["items"] == [] and found["pledged_total"]["value"] == "1,050" and not found["by_meaning"]
    unclear = lookup(*store(AUGUST), "가나", "다법인이 담보로 맡긴 가나 주식은 모두 몇 주인가요?", "2023-08-31")
    assert unclear == {"pledged_total": {"status": "undecided"}, "items": [], "by_meaning": False}
