import re

from riskgraph.domain.disclosure_history import KINDS, disclosure_histories, history_kind, size_text, with_size


def test_a_title_is_placed_as_a_behaviour_filing_a_rights_issue_or_a_watch_event():
    placed = {"주요사항보고서(전환사채권발행결정)": "convertible_bond_issue",
              "최대주주변경을수반하는주식양수도계약체결": "share_transfer_contract",     # the second title rules
              "주요사항보고서(유상증자결정)": "rights_issue",
              "횡령ㆍ배임혐의발생": "embezzlement_suspected",                         # an allegation is not shown as a fact
              "횡령ㆍ배임혐의진행사항": "embezzlement_suspected",
              "횡령ㆍ배임사실확인": "embezzlement_confirmed",
              "횡령ㆍ배임 사실확인(자회사의 주요경영사항)": "embezzlement_confirmed",
              "상장폐지결정": "delisting_decision",
              "주요사항보고서(해외증권시장주권등상장폐지결정)": None,          # leaving an overseas market is not this kind
              "주권매매거래정지(자진상장폐지결정)": None,                      # nor is a company leaving the market by its own choice
              "상장폐지결정(자회사의주요경영사항)": None,                      # nor a subsidiary's delisting, shown under its parent
              "회생절차개시신청(자회사의 주요경영사항)": None,
              "[기재정정]횡령ㆍ배임혐의발생": None,                                   # a later version is not a new event
              "[기재정정]주요사항보고서(유상증자결정)": None,
              "금전대여결정(대여기간연장)": None,
              "분기보고서 (2023.03)": None}
    assert {title: history_kind(title) for title in placed} == placed
    assert set(placed.values()) - {None} <= set(KINDS)


def test_each_company_gets_its_events_in_date_order_with_sizes_where_the_body_was_read():
    rows = [{"dart_corp_code": "1", "company": "가나", "stock_code": "000010", "market": "K", "title": "금전대여결정",
             "receipt_no": "20230302000001", "published_at": "2023-03-02"},
            {"dart_corp_code": "1", "company": "가나다", "stock_code": "000010", "market": "K", "title": "타인에대한채무보증결정",
             "receipt_no": "20220105000002", "published_at": "2022-01-05"},
            {"dart_corp_code": "1", "company": "가나다", "stock_code": "000010", "market": "K", "title": "분기보고서 (2023.03)",
             "receipt_no": "20230515000003", "published_at": "2023-05-15"},
            {"dart_corp_code": "2", "company": "라마", "stock_code": "000020", "market": "E", "title": "사업보고서 (2022.12)",
             "receipt_no": "20230320000004", "published_at": "2023-03-20"}]
    found = disclosure_histories(rows, {"20220105000002": "자기자본대비 5.85%"})
    assert found["period"] == ["2022-01-05", "2023-05-15"]
    assert found["companies"] == [
        {"name": "가나다", "stock_code": "000010", "market": "K",        # the name on its latest filing
         "events": [["2022-01-05", "debt_guarantee", "타인에대한채무보증결정", "20220105000002", "자기자본대비 5.85%", 0],
                    ["2023-03-02", "lending", "금전대여결정", "20230302000001", "", 0]]},
        {"name": "라마", "stock_code": "000020", "market": "E", "events": []}]   # searched for and found empty, not missing


def test_a_size_reads_as_the_form_s_own_item_and_value():
    assert size_text("자기자본대비(%)", 5.85) == "자기자본대비 5.85%"
    assert size_text("권면총액(원)", 3500000000.0) == "권면총액 3,500,000,000원"
    assert size_text("담보설정금액", 12.0) == "담보설정금액 12"


def test_a_later_notice_about_the_same_matter_is_marked_as_a_follow_up():
    def row(day: str, title: str, receipt: str) -> dict:
        return {"dart_corp_code": "1", "company": "가나", "stock_code": "000010", "market": "K", "title": title,
                "receipt_no": receipt, "published_at": day}

    found = disclosure_histories([row("2020-05-08", "횡령ㆍ배임혐의발생", "1"), row("2020-06-19", "주권매매거래정지기간변경(상장적격성 실질심사 대상 결정)", "2"),
                                  row("2022-03-03", "횡령ㆍ배임혐의진행사항", "3"), row("2022-05-02", "금전대여결정(기간변경)", "4"),
                                  row("2022-06-01", "주권매매거래정지(투자자보호)", "5"), row("2022-06-20", "주권매매거래정지기간변경(투자자보호)", "6"),
                                  row("2022-07-01", "상장폐지결정", "7"), row("2022-07-08", "기타경영사항(자율공시)(상장폐지결정등효력정지가처분신청)", "8")], {})
    assert [(event[1], event[5]) for event in found["companies"][0]["events"]] == [
        ("embezzlement_suspected", 0), ("delisting_cause", 0),  # the halt's new period is how a delisting cause is first announced
        ("embezzlement_suspected", 1), ("lending", 0), ("investor_protection_halt", 0), ("investor_protection_halt", 1),
        ("delisting_decision", 0), ("delisting_decision", 1)]  # the company contesting the decision follows it up


def test_every_kind_has_a_name_a_lane_and_a_plain_explanation():
    for kind, (label, lane, plain) in KINDS.items():
        assert label and plain.endswith("니다."), kind
        assert lane in ("지배권", "자금 조달", "보증과 대여", "영업", "기업이 알린 문제", "거래소가 내린 조치"), kind
        assert not re.search(r"(?<!자)회사", plain), kind  # one word for the entity on the page: 기업 (자회사 is a term of its own)


def test_troubles_a_company_reports_and_measures_the_exchange_takes_sit_in_separate_lanes():
    told = {kind for kind, (_, lane, _) in KINDS.items() if lane == "기업이 알린 문제"}
    taken = {kind for kind, (_, lane, _) in KINDS.items() if lane == "거래소가 내린 조치"}
    assert told == {"embezzlement_suspected", "embezzlement_confirmed", "rehabilitation", "accounting_violation"}
    assert taken == {"unfaithful_disclosure", "delisting_decision", "delisting_cause", "managed_issue", "rumour_halt",
                     "investor_protection_halt", "report_not_filed"}


def test_later_filings_extend_the_histories_without_repeating_what_is_there():
    from riskgraph.domain.disclosure_history import extended

    base = {"period": ["2019-01-02", "2023-12-29"], "kinds": {"lending": {}},
            "companies": [{"name": "가나", "stock_code": "000010", "market": "K",
                           "events": [["2023-03-02", "lending", "금전대여결정", "20230302000001", "자기자본대비 3%", 0]]}]}

    def row(day: str, title: str, receipt: str, code: str = "000010", name: str = "가나", market: str = "K") -> dict:
        return {"dart_corp_code": "x", "company": name, "stock_code": code, "market": market, "title": title,
                "receipt_no": receipt, "published_at": day}

    found = extended(base, [row("2023-03-02", "금전대여결정", "20230302000001"),                      # already there
                            row("2024-02-01", "관리종목지정", "20240201000002", name="가나홀딩스", market="E"),
                            row("2024-02-05", "분기보고서 (2023.12)", "20240205000003", name="가나홀딩스", market="E"),  # not shown
                            row("2024-03-04", "횡령ㆍ배임혐의발생", "20240304000004", code="000020", name="다라")],
                     through="2024-03-05")
    assert found["period"] == ["2019-01-02", "2024-03-05"] and found["kinds"] == {"lending": {}}
    assert found["companies"] == [
        {"name": "가나홀딩스", "stock_code": "000010", "market": "E", "old": [["가나", "2024-02-01"]],   # named by its latest filing
         "events": [["2023-03-02", "lending", "금전대여결정", "20230302000001", "자기자본대비 3%", 0],
                    ["2024-02-01", "managed_issue", "관리종목지정", "20240201000002", "", 0]]},
        {"name": "다라", "stock_code": "000020", "market": "K",
         "events": [["2024-03-04", "embezzlement_suspected", "횡령ㆍ배임혐의발생", "20240304000004", "", 0]]}]
    assert base["companies"][0]["name"] == "가나" and len(base["companies"][0]["events"]) == 1        # the base is left as it was


def test_former_names_are_kept_once_each_latest_first_and_never_the_name_in_use():
    from riskgraph.domain.disclosure_history import with_former_names

    company = {"name": "라마", "stock_code": "000010", "market": "K", "events": []}
    found = with_former_names(company, [("KTB가나", "2020-03-27"), ("케이티비가나", "2020-03-27"), ("다라", "2022-03-30")])
    assert found == {**company, "old": [["다라", "2022-03-30"], ["KTB가나", "2020-03-27"], ["케이티비가나", "2020-03-27"]]}
    assert with_former_names(found, [("다라", "2022-03-30"), ("KTB 가나", "2019-05-02")]) == found   # merging again adds nothing
    assert with_former_names(company, [("라 마", "2020-03-27")]) == company                         # no field when nothing is left
    returned = with_former_names({**found, "name": "다라"}, [("라마", "2024-03-29")])                # the company took an old name back
    assert returned["old"] == [["라마", "2024-03-29"], ["KTB가나", "2020-03-27"], ["케이티비가나", "2020-03-27"]]
    assert "old" not in company                                                                     # what was given is left as it was


def test_a_new_name_in_the_listing_leaves_the_stored_one_as_a_former_name():
    from riskgraph.domain.disclosure_history import extended

    def row(day: str, name: str, receipt: str) -> dict:
        return {"dart_corp_code": "x", "company": name, "stock_code": "000010", "market": "K", "title": "기업설명회(IR)개최",
                "receipt_no": receipt, "published_at": day}

    base = {"period": ["2019-01-02", "2026-12-11"], "kinds": {},
            "companies": [{"name": "나", "stock_code": "000010", "market": "K", "old": [["가", "2020-03-27"]], "events": []}]}
    unchanged = extended(base, [row("2026-12-12", "나", "1")], "2026-12-12")
    assert unchanged["companies"] == base["companies"]
    renamed = extended(unchanged, [row("2026-12-14", "다", "2"), row("2026-12-15", "다", "3")], "2026-12-15")
    assert renamed["companies"][0]["old"] == [["나", "2026-12-14"], ["가", "2020-03-27"]]
    assert extended(renamed, [], "2026-12-16")["companies"] == renamed["companies"]                 # a day without filings keeps them


def test_a_filing_that_only_tells_an_outcome_without_guilt_is_a_follow_up():
    confirmed = ["2026-07-13", "embezzlement_confirmed", "횡령ㆍ배임사실확인", "20260713800795", "", 0]
    assert with_size(confirmed, "불송치") == [*confirmed[:4], "불송치", 1]
    assert with_size([*confirmed[:4], "무죄", 1], "50억 원") == [*confirmed[:4], "50억 원", 0]  # the mark goes with the size
    later = ["2026-07-13", "embezzlement_suspected", "횡령ㆍ배임혐의진행사항", "20260713900001", "", 1]
    assert with_size(later, "50억 원") == [*later[:4], "50억 원", 1]
