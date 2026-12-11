import case_events


def test_titles_are_sorted_into_adverse_events_and_routine_ones_are_left_out():
    kind = case_events.event
    assert kind("횡령ㆍ배임혐의발생") == "embezzlement" and kind("[기재정정]횡령ㆍ배임사실확인") == "embezzlement"
    assert kind("불성실공시법인지정(공시번복)") == "unfaithful_disclosure" and kind("불성실공시법인지정예고(공시불이행)") is None
    assert kind("주권매매거래정지기간변경(상장폐지 사유 발생)") == "delisting_cause"
    assert kind("주권매매거래정지기간변경(상장적격성 실질심사 대상 결정)") == "delisting_cause"
    assert kind("상장폐지결정(코스닥시장 이전상장)") is None and kind("주권매매거래정지(무상증자)") is None
    assert kind("주권매매거래정지기간변경(상장폐지 사유 해소)") is None
    assert kind("주요사항보고서(회생절차개시신청)") == "rehabilitation"
    assert kind("주권매매거래정지(풍문 또는 보도 관련)") == "rumour_halt"
    assert kind("주권매매거래정지(관리종목지정사유발생)") == "managed_issue"


def test_each_company_keeps_its_first_event_and_a_news_item_is_matched_by_name_and_time():
    rows = [{"dart_corp_code": "1", "company": "가나", "title": "횡령ㆍ배임혐의발생", "receipt_no": "20230302000001", "published_at": "2023-03-02"},
            {"dart_corp_code": "1", "company": "가나", "title": "불성실공시법인지정", "receipt_no": "20220105000001", "published_at": "2022-01-05"},
            {"dart_corp_code": "2", "company": "다라", "title": "단일판매ㆍ공급계약체결", "receipt_no": "20230101000001", "published_at": "2023-01-01"}]
    found = case_events.companies(rows)
    assert list(found) == ["1"] and found["1"]["first_event_day"] == "2022-01-05"
    assert sorted(found["1"]["events"]) == ["embezzlement", "unfaithful_disclosure"]
    status = lambda item: case_events.news_status(item, found, {"9": ["2023-10-18"]})  # noqa: E731
    assert status({"company": "가나", "event_day": "2023-03"}) == "confirmed"
    assert status({"company": "가나", "event_day": "2021-01-01"}) == "news_only"
    assert status({"company": "마바", "event_day": None}) == "news_only"
    assert status({"company": "옛이름", "stock_code": "9", "event_day": "2023-10"}) == "inquiry_only"


def test_a_renamed_company_is_matched_by_its_stock_code():
    rows = [{"dart_corp_code": "1", "company": "새이름", "stock_code": "000001", "title": "주요사항보고서(회생절차개시신청)",
             "receipt_no": "20230314000001", "published_at": "2023-03-14"}]
    found = case_events.companies(rows)
    assert case_events.news_status({"company": "옛이름", "stock_code": "000001", "event_day": "2023-03"}, found) == "confirmed"
    assert case_events.news_status({"company": "옛이름", "event_day": "2023-03"}, found) == "news_only"


def test_more_halt_reasons_and_rumour_inquiries_are_recognised():
    kind = case_events.event
    assert kind("주권매매거래정지(투자자 보호)") == "investor_protection_halt"
    assert kind("주권매매거래정지(회계처리 기준위반)") == "accounting_violation"
    assert kind("주권매매거래정지기간변경(사업보고서 미제출)") == "report_not_filed"
    rows = [{"stock_code": "9", "title": "조회공시요구(풍문또는보도)", "published_at": "2023-10-18"},
            {"stock_code": "9", "title": "조회공시요구(풍문또는보도)에대한답변(부인)", "published_at": "2023-10-19"}]
    assert case_events.inquiries(rows) == {"9": ["2023-10-18"]}


# Cases recalled independently of the collection, by stock code because several were renamed since.
# If one goes missing, a whole class of companies was probably dropped (delisted firms were, once).
KNOWN = {"048260": "embezzlement", "012200": "embezzlement", "020560": "embezzlement", "003620": "rehabilitation",
         "078130": "rehabilitation", "377460": "rehabilitation", "033340": "rehabilitation",
         "136510": "unfaithful_disclosure", "215090": "unfaithful_disclosure", "950160": "delisting_cause"}


def test_known_cases_are_in_the_collected_event_companies():
    import json

    collected = json.loads(case_events.TARGET.read_text(encoding="utf-8"))
    kinds = {entry["stock_code"]: set(entry["events"]) for entry in collected.values()}
    assert {code: kind for code, kind in KNOWN.items() if kind not in kinds.get(code, set())} == {}
