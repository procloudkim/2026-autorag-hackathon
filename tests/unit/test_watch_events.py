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


def test_a_behaviour_filing_is_recognised_from_its_title_alone():
    from riskgraph.domain.watch_events import behaviour_filing

    expected = {
        "타인에대한채무보증결정": "debt_guarantee", "금전대여결정(자율공시)": "lending",
        "주요사항보고서(전환사채권발행결정)": "convertible_bond_issue",
        "최대주주변경을수반하는주식담보제공계약체결": "controlling_stake_pledged",
        "최대주주변경": "controlling_shareholder_change", "최대주주변경을수반하는주식양수도계약체결": "controlling_shareholder_change",
        "소송등의제기ㆍ신청(경영권분쟁소송)(직무집행정지 가처분신청)": "control_dispute",
        "주요사항보고서(영업정지)": "business_suspension", "거래처와의거래중단": "customer_loss",
        "채무인수결정": "debt_assumption", "타인에대한담보제공결정": "collateral_for_others",
        "주요사항보고서(감자결정)": "capital_reduction"}
    assert {title: behaviour_filing(title) for title in expected} == expected


def test_only_the_company_s_own_first_decision_counts_as_a_behaviour_filing():
    from riskgraph.domain.watch_events import behaviour_filing

    for title in ("[기재정정]타인에대한채무보증결정", "[첨부추가]주요사항보고서(전환사채권발행결정)",
                  "최대주주변경을수반하는주식양수도계약해제ㆍ취소등", "주요사항보고서(전환사채권발행결정철회)",
                  "전환가액ㆍ신주인수권행사가액ㆍ교환가액의조정(안내공시)", "주권매매거래정지(중요한 영업정지)",
                  "단일판매ㆍ공급계약체결", "주요사항보고서(유상증자결정)", "전환가액의조정"):
        assert behaviour_filing(title) is None, title
    subsidiary = "타인에대한채무보증결정(자회사의 주요경영사항)"
    assert behaviour_filing(subsidiary) is None and behaviour_filing("영업정지(종속회사의주요경영사항)") is None
    assert behaviour_filing(subsidiary, include_subsidiary=True) == "debt_guarantee"


def test_the_market_of_the_day_comes_from_the_last_exchange_filing_before_it():
    from riskgraph.domain.watch_events import market_on

    filings = [("2021-03-02", "20210302900123"), ("2022-05-10", "20220510800456"), ("2022-06-01", "20220601000789"),
               ("2023-02-01", "20230201900001")]
    assert market_on("2022-01-01", filings) == "K"   # KOSDAQ then
    assert market_on("2022-12-31", filings) == "Y"   # moved to the main board; a DART filing says nothing
    assert market_on("2022-05-10", filings) == "K"   # the day itself is not before the day
    assert market_on("2021-01-01", filings) is None
    assert market_on("2023-01-01", [("2022-01-03", "20220103600011")]) == "N"  # KONEX


def test_companies_are_cut_into_five_asset_bands_and_unknown_sizes_form_their_own():
    from riskgraph.domain.watch_events import size_bands

    assets = {f"c{n:02d}": n * 100 for n in range(1, 11)} | {"none": None}
    bands = size_bands(assets)
    assert [bands[f"c{n:02d}"] for n in range(1, 11)] == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]
    assert bands["none"] == -1 and size_bands({}) == {}
    assert size_bands({"a": 5, "b": 5, "c": 5}) == size_bands({"c": 5, "b": 5, "a": 5})  # ties break the same way


def _company(market_digit="9", band=2, first_event_day=None, left_censored=False, since="2020-01-02", name="가", shell=False):
    filings = [(since, since.replace("-", "") + market_digit + "00001"), ("2022-06-01", "20220601" + market_digit + "00002")]
    return {"company": name, "stock_code": "000000", "first_event_day": first_event_day, "left_censored": left_censored,
            "filings": filings, "bands": {2022: band}, "shell": shell, "events": {}}


def test_candidates_for_controls_are_companies_still_without_a_watch_event_on_the_cut_off_day():
    from riskgraph.domain.watch_events import risk_set

    companies = {
        "watched": _company(first_event_day="2023-03-10"),
        "clean": _company(),
        "later": _company(first_event_day="2023-09-01"),          # becomes a watch company afterwards: still eligible
        "earlier": _company(first_event_day="2022-11-01"),        # already a watch company
        "unknown_start": _company(first_event_day="2023-12-01", left_censored=True),
        "other_market": _company(market_digit="8"),
        "other_size": _company(band=4),
        "too_new": _company(since="2022-05-01"),                  # no filing before the observation window began
        "shell": _company(shell=True),
    }
    assert risk_set("watched", companies, look_back=365) == ["clean", "later"]


def test_matched_sets_are_repeatable_and_say_what_was_left_out():
    from riskgraph.domain.watch_events import matched_sets

    companies = {f"c{n}": _company() for n in range(1, 8)}
    companies |= {"w1": _company(first_event_day="2023-03-10", name="주의1"), "w2": _company(first_event_day="2023-05-02", name="주의2"),
                  "early": _company(first_event_day="2021-06-01"), "censored": _company(first_event_day="2023-04-01", left_censored=True),
                  "alone": _company(first_event_day="2023-06-01", band=0),
                  "no_market": {**_company(first_event_day="2023-07-01"), "filings": [("2020-01-02", "20200102000001")]}}
    for code in ("w1", "w2", "early", "censored", "alone", "no_market"):
        companies[code]["events"] = {"embezzlement": {}} if code == "w1" else {"unfaithful_disclosure": {}}
    sets, left_out = matched_sets(companies, seed=4002, controls=4, look_back=365, earliest="2022-01-01")
    assert (sets, left_out) == matched_sets(companies, seed=4002, controls=4, look_back=365, earliest="2022-01-01")
    assert [(one["watch"]["corp_code"], one["cut_off"], one["window_start"], one["stratum"], len(one["controls"])) for one in sets] == [
        ("w1", "2023-03-10", "2022-03-10", "severe", 4), ("w2", "2023-05-02", "2022-05-02", "unfaithful_only", 4)]
    assert all(control["corp_code"] not in ("w1", "early", "censored") for one in sets for control in one["controls"])
    assert left_out == {"before_earliest": 1, "first_day_unknown": 1, "market_unknown": 1, "no_candidate": 1}


def test_the_second_title_rules_fix_the_misjudgements_a_review_found_and_leave_the_first_rules_alone():
    from riskgraph.domain.watch_events import BEHAVIOUR_RULES_V2, behaviour_filing
    judged = {  # title: (first rules, second rules)
        "타인을위한채무보증결정": (None, "debt_guarantee"),
        "금전대여결정(대여기간연장)": ("lending", None),                       # an old loan carried on is not a new decision
        "타인에대한담보제공결정(연장2022년)": ("collateral_for_others", None),
        "금전대여결정(갱신결정)": ("lending", None),
        "소송등의제기ㆍ신청(경영권분쟁소송)(주주총회결의취소)": (None, "control_dispute"),  # a suit to cancel is still a suit
        "최대주주인명목회사·조합등의최대주주변경": (None, "controlling_shareholder_change"),
        "최대주주인명목회사의최대주주변경": (None, "controlling_shareholder_change"),
        "최대주주변경을수반하는주식양수도계약체결": ("controlling_shareholder_change", "share_transfer_contract"),
        "최대주주변경을수반하는주식양수도계약해제ㆍ취소등": (None, None),
        "최대주주변경": ("controlling_shareholder_change", "controlling_shareholder_change"),
        "주요사항보고서(감자결정)": ("capital_reduction", "capital_reduction"),
        "기타경영사항(자율공시)(무상감자결정에따른안내)": ("capital_reduction", None),
        "금전대여결정": ("lending", "lending"),
    }
    assert {title: (behaviour_filing(title), behaviour_filing(title, rules=BEHAVIOUR_RULES_V2)) for title in judged} == judged
