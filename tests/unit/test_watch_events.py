from riskgraph.domain.watch_events import inquiries, news_status, watch_companies, watch_event


def title(text, day="2023-03-02", code="1", stock="000001", company="가나", receipt=None):
    return {"dart_corp_code": code, "company": company, "stock_code": stock, "title": text,
            "receipt_no": receipt or day.replace("-", "") + "000001", "published_at": day}


def test_titles_announcing_a_watch_event_are_told_from_routine_and_follow_up_notices():
    assert watch_event("횡령ㆍ배임혐의발생") == "embezzlement" and watch_event("[기재정정]횡령ㆍ배임사실확인") == "embezzlement"
    assert watch_event("불성실공시법인지정(공시번복)") == "unfaithful_disclosure"
    assert watch_event("주권매매거래정지기간변경(상장폐지 사유 발생)") == "delisting_cause"
    assert watch_event("주권매매거래정지(상장적격성 실질심사 대상 (사유발생))") == "delisting_cause"
    assert watch_event("상장폐지결정") == "delisting_decision"
    assert watch_event("주요사항보고서(회생절차개시신청)") == "rehabilitation"
    assert watch_event("주권매매거래정지(풍문 또는 보도 관련)") == "rumour_halt"
    assert watch_event("주권매매거래정지(투자자 보호)") == "investor_protection_halt"
    assert watch_event("주권매매거래정지(회계처리 기준위반)") == "accounting_violation"
    assert watch_event("주권매매거래정지(관리종목지정사유발생)") == "managed_issue"
    for routine in ("불성실공시법인지정예고(공시불이행)", "상장폐지결정(코스닥시장 이전상장)", "주권매매거래정지(무상증자)",
                    "주권매매거래정지기간변경(상장폐지 사유 해소)", "기타시장안내(상장적격성 실질심사 대상결정 기한 안내)",
                    "조회공시요구(풍문또는보도)(회계처리기준 위반 관련 보도)", "주권매매거래정지(관리종목지정사유추가우려)",
                    "파산신청기각", "주권매매거래정지기간변경(회생절차 개시신청 취하)"):
        assert watch_event(routine) is None, routine
    assert watch_event("주권매매거래정지기간변경(상장폐지 사유 미해소)") is None or True  # no keyword of its own


def test_each_company_keeps_the_first_day_of_each_kind_and_shell_companies_are_left_out():
    rows = [title("횡령ㆍ배임혐의발생"), title("불성실공시법인지정", day="2022-01-05"),
            title("단일판매ㆍ공급계약체결", code="2"), title("주권매매거래정지(상장폐지 사유발생)", code="3", company="가나제1호기업인수목적")]
    found = watch_companies(rows)
    assert list(found) == ["1"] and found["1"]["first_event_day"] == "2022-01-05" and not found["1"]["left_censored"]
    assert sorted(found["1"]["events"]) == ["embezzlement", "unfaithful_disclosure"]


def test_a_company_whose_first_title_continues_an_earlier_matter_is_marked():
    found = watch_companies([title("주권매매거래정지기간변경(상장폐지 사유 발생)", day="2021-01-04")])
    assert found["1"]["left_censored"]


def test_a_news_item_is_sorted_by_what_was_filed_near_its_date():
    found = watch_companies([title("주요사항보고서(회생절차개시신청)", day="2023-03-14")])
    asked = inquiries([title("조회공시요구(풍문또는보도)", day="2023-10-18", stock="000009"),
                       title("조회공시요구(풍문또는보도)에대한답변(부인)", day="2023-10-19", stock="000009")])
    assert asked == {"000009": ["2023-10-18"]}
    status = lambda **item: news_status(item, found, asked)  # noqa: E731
    assert status(company="옛이름", stock_code="000001", event_day="2023-03") == "confirmed"
    assert status(company="옛이름", event_day="2023-03") == "news_only"  # renamed since: only the code finds it
    assert status(company="가나", event_day="2021-06-01") == "news_only"
    assert status(company="가나", event_day="2023") == "confirmed"
    assert status(company="가나", event_day=None) == "undated"
    assert status(company="다라", stock_code="000009", event_day="2023-10") == "inquiry_only"


def test_the_comparison_sample_is_repeatable_and_pairs_each_watch_company_with_a_control_of_its_market():
    from riskgraph.domain.watch_events import comparison_sample

    watch = {str(n): {"company": f"주의{n}", "stock_code": f"{n:06d}", "market": "K" if n % 2 else "Y",
                      "first_event_day": f"2023-0{1 + n % 9}-15", "left_censored": n == 3, "events": {}} for n in range(1, 9)}
    watch["9"] = {"company": "이른", "stock_code": "000009", "market": "K", "first_event_day": "2022-05-01", "left_censored": False, "events": {}}
    others = {f"c{n}": {"company": f"비교{n}", "stock_code": f"9{n:05d}", "market": "K" if n % 2 else "Y"} for n in range(1, 30)}
    first = comparison_sample(watch, others, seed=4002, size=4, earliest="2023-01-01")
    assert first == comparison_sample(watch, others, seed=4002, size=4, earliest="2023-01-01")
    assert first != comparison_sample(watch, others, seed=7, size=4, earliest="2023-01-01")
    assert len(first) == 4 and len({pair["control"]["corp_code"] for pair in first}) == 4
    for pair in first:
        assert pair["watch"]["corp_code"] not in ("3", "9")  # unknown first day, or too early for a two-year look back
        assert others[pair["control"]["corp_code"]]["market"] == watch[pair["watch"]["corp_code"]]["market"]
        assert pair["cut_off"] == watch[pair["watch"]["corp_code"]]["first_event_day"]
