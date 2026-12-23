from decimal import Decimal

from riskgraph.domain.table_facts import (
    correction_failures,
    correction_notes,
    correction_text_matches,
    days_after,
    item_names,
    names_elsewhere,
    plain_name,
    read_table,
    sum_failures,
    typed,
    unread_rows,
)

# Cells are (text, rowspan, colspan), as they come out of a filing's HTML table.
GUARANTEE = [
    [("1. 채무자", 1, 3), ("주식회사 파크시티", 1, 2)],
    [("3. 채무(차입)금액(원)", 1, 3), ("188,400,000,000", 1, 2)],
    [("4. 채무보증내역", 5, 1), ("채무보증금액(원)", 1, 2), ("188,400,000,000", 1, 2)],
    [("자기자본대비(%)", 1, 2), ("3.52", 1, 2)],
    [("대규모법인여부", 1, 2), ("해당", 1, 2)],
    [("채무보증기간", 2, 1), ("시작일", 1, 1), ("2023-08-21", 1, 2)],
    [("종료일", 1, 1), ("2024-08-19", 1, 2)],
]
CONVERSION = [
    [("1. 조정에 관한 사항", 2, 2), ("회차", 1, 1), ("상장여부", 1, 1), ("조정전 전환가액 (원)", 1, 1), ("조정후 전환가액 (원)", 1, 2)],
    [("2", 1, 1), ("비상장", 1, 1), ("6,466", 1, 1), ("6,242", 1, 2)],
    [("3. 조정사유", 1, 2), ("시가하락에 따른 전환가액의 조정", 1, 5)],
]
PLEDGES = [
    [("연번", 1, 1), ("주식등의 수", 1, 1), ("계약 상대방", 1, 1), ("계약체결 (변경)일", 1, 1), ("비율", 1, 1)],
    [("1", 1, 1), ("800,000", 1, 1), ("대구은행", 1, 1), ("2022.11.10", 1, 1), ("1.72", 1, 1)],
    [("2", 1, 1), ("8,325,000", 1, 1), ("대구은행", 1, 1), ("2023년 05월 10일", 1, 1), ("17.91", 1, 1)],
    [("합계(주식등의 수)", 1, 1), ("9,125,000", 1, 1), ("합계(비율)", 1, 1), ("19.63", 1, 2)],
]


def by_label(facts):
    return {(fact.path, fact.key, fact.column): fact for fact in facts}


def test_label_and_value_rows_carry_the_labels_of_the_groups_that_span_them():
    facts = by_label(read_table(GUARANTEE))
    assert facts[("1. 채무자",), None, None].text == "주식회사 파크시티"
    amount = facts[("4. 채무보증내역", "채무보증금액(원)"), None, None]
    assert (amount.number, amount.unit) == (Decimal("188400000000"), "원")
    assert facts[("4. 채무보증내역", "자기자본대비(%)"), None, None].number == Decimal("3.52")
    assert facts[("4. 채무보증내역", "채무보증기간", "시작일"), None, None].day == "2023-08-21"
    assert facts[("4. 채무보증내역", "채무보증기간", "종료일"), None, None].day == "2024-08-19"


def test_a_header_row_names_the_columns_of_the_value_rows_below_it():
    facts = by_label(read_table(CONVERSION))
    after = facts[("1. 조정에 관한 사항",), "2", "조정후 전환가액 (원)"]
    assert (after.number, after.unit) == (Decimal("6242"), "원")
    assert facts[("1. 조정에 관한 사항",), "2", "상장여부"].text == "비상장"
    assert facts[("3. 조정사유",), None, None].text == "시가하락에 따른 전환가액의 조정"


def test_a_row_that_says_the_same_in_every_column_is_not_the_header_of_the_rows_below_it():
    income = [[("투자주식의 평가방법", 1, 1), ("원가법", 1, 1), ("원가법", 1, 1)],
              [("기 간", 1, 1), ("2023.01.01 ~ 2023.03.31", 1, 1), ("2022.01.01 ~ 2022.12.31", 1, 1)],
              [("기본주당순이익", 1, 1), ("779", 1, 1), ("2,025", 1, 1)]]
    assert names_elsewhere(income) == {2: ("2023.01.01 ~ 2023.03.31", "2022.01.01 ~ 2022.12.31")}


def test_an_item_is_named_as_a_question_would_say_it():
    assert [plain_name(name) for name in ("4. 채무보증내역", "- 자기자본 대비(%)", "가. 요약 연결재무정보 (단위 : 천원)", "【특정인에 대한 대상자별 사채발행내역】", "(주1)")] == [
        "채무보증내역", "자기자본대비", "요약연결재무정보", "특정인에대한대상자별사채발행내역", ""]
    assert item_names(GUARANTEE)[2] == {"채무보증금액"}
    assert item_names([[("구분", 1, 1), ("금액", 1, 1), ("비율", 1, 1)], [("1", 1, 1), ("5,000", 1, 1), ("2.5", 1, 1)]]) == {}  # a number is no name


def test_a_total_row_is_read_as_labelled_values_and_checked_against_its_column():
    facts = read_table(PLEDGES)
    named = by_label(facts)
    assert named[(), "2", "주식등의 수"].number == Decimal("8325000")
    assert named[(), "2", "계약체결 (변경)일"].day == "2023-05-10"
    assert named[("합계(주식등의 수)",), None, None].number == Decimal("9125000")
    assert sum_failures(facts) == []


def test_a_total_that_differs_from_the_sum_of_its_rows_is_reported():
    wrong = PLEDGES[:3] + [[("합계(주식등의 수)", 1, 1), ("9,124,990", 1, 1), ("합계(비율)", 1, 1), ("19.63", 1, 2)]]
    assert sum_failures(read_table(wrong)) == [("합계(주식등의 수)", "합계(주식등의 수): 행의 합 9125000, 기재 9124990")]


def test_a_blank_component_is_not_zero_or_a_sum_of_the_other_rows():
    missing = [*PLEDGES[:2], [PLEDGES[2][0], ("-", 1, 1), *PLEDGES[2][2:]], PLEDGES[3]]
    [(label, note)] = sum_failures(read_table(missing))
    assert label == "합계(주식등의 수)" and "행" in note and "800000" not in note


def test_values_are_typed_by_their_text_and_the_unit_in_the_label():
    assert typed("△62,681", "당기순이익") == (Decimal("-62681"), None, None)
    assert typed("-", "채무보증금액(원)") == (None, None, "원")
    assert typed("2023.08.10", "계약체결일") == (None, "2023-08-10", None)
    assert typed("1,860,000", "보통주식 (주)") == (Decimal("1860000"), None, "주")
    assert typed("기아자동차", "3. 계약상대") == (None, None, None)
    assert typed("2023.13.45", "계약체결일") == (None, None, None)


def test_rows_that_yield_no_fact_are_listed_and_header_rows_are_not_counted_as_unread():
    stray = CONVERSION + [[("7", 1, 1), ("8", 1, 1), ("9", 1, 1), ("남는 행", 1, 1)]]
    assert unread_rows(CONVERSION) == []
    assert unread_rows(stray) == [3]


def test_a_bracketed_amount_is_a_negative_number_as_in_financial_statements():
    from decimal import Decimal

    from riskgraph.domain.table_facts import typed

    assert typed("(2,757)", "영업이익") == (Decimal("-2757"), None, None)
    assert typed("(주)가나", "상대방")[0] is None and typed("(2)", "구분")[0] is None


def test_a_mistyped_amount_is_left_as_text():
    from riskgraph.domain.table_facts import typed

    assert typed("30,1000,000,000", "금액(원)")[0] is None and str(typed("30,100,000,000", "금액(원)")[0]) == "30100000000"
    assert str(typed("1234.5", "금액")[0]) == "1234.5"


def test_empty_correction_is_not_an_excerpt_of_a_populated_body():
    correction = [
        [("항목", 1, 1), ("정정전", 1, 1), ("정정후", 1, 1)],
        [("주요내용", 1, 1), ("유보", 1, 1), ("-", 1, 1)],
        [("종료일", 1, 1), ("미정", 1, 1), ("", 1, 1)],
        [("비고", 1, 1), ("예정", 1, 1), ("-", 1, 1)],
    ]
    body = [[("주요내용", 1, 1), ("- 일정 변경", 1, 1)],
            [("종료일", 1, 1), ("2023-07-28", 1, 1)], [("비고", 1, 1), ("-", 1, 1)]]
    failures = correction_failures(read_table(correction) + read_table(body, 1))
    assert [item for item, _ in failures] == ["주요내용", "종료일"]


def test_dart_line_breaks_do_not_change_correction_text_or_erase_words():
    assert correction_text_matches("만기일&cr(상환일)에 지급", "만기일 (상환일)에 지급")
    assert correction_text_matches("분할비율 0.76", "가. 분할비율&cr&cr0.76")
    assert not correction_text_matches("분할비율 0.76", "분할비율&cr0.67")
    assert not correction_text_matches("A&credit", "Aedit")


def test_what_identifies_a_person_is_recognised_by_label_or_by_value():
    from riskgraph.domain.table_facts import personal

    assert personal("출생년월") and personal("주 소") and personal("권 유 자:") and personal("휴대전화")
    assert personal("비고", "800101-1234567") and personal("", "(전 화)02-2007-7700")
    assert not personal("생산능력(톤)", "134-81-32459") and not personal("계약기간", "2023-06-01 ~ 2023-12-01")


def test_unbounded_ambiguous_or_private_notes_are_never_copied():
    text = ("<정정전 1.> 참조 <정정후 1.> 참조 <정정전 1.> 연 3% <정정전1.> 연 4% "
            "<정정후 1.> 연락처 기재 <정정전 2.> user@example.invalid <정정후 2.> 끝을 모르는 문단")
    assert correction_notes(text) == {}


def test_running_text_is_checked_word_by_word():
    from riskgraph.domain.table_facts import mentions_person

    for passage in ("성명 홍길동 생년월일 - 성별 남", "2 홍길동 특별관계자 800101 의결권있는 주식 1,000",
                    "주 소 서울특별시 어느구 어느로 1", "담당자명 홍길동 tel 02-123-4567", "홍길동 1980-01-01 발행회사 임원",
                    "홍길동 1980년 1월 사외이사 후보", "9. 담당자 담당부서(담당자) 홍보팀(홍길동 팀장)", "담 당 자 홍길동", "하자보수금 청구소송 홍길동 외 3명 피고 가나건설"):
        assert mentions_person(passage), passage
    for passage in ("성명 (명칭) 보고자와의 관계 생년월일 또는 사업자등록번호 등", "최대주주 소유주식 가운데 1,000주 소각", "1 주식회사 가나 본인 134-81-32459 의결권있는 주식 800,101",
                    "계열회사 1,000,000,000 230630~본채무상환", "발행일 2019-03-21 만기 2022년 3월 21일", "가나건설 외 3개사 연대보증"):
        assert not mentions_person(passage), passage


def test_a_table_about_a_person_or_listing_plaintiffs_is_named_as_a_whole():
    from riskgraph.domain.table_facts import tables_about_people

    rows = [
        (1, "성명 홍길동 생년월일 800101 성별 남"), (1, "변경일 변경원인 증감주식수"), (1, "2023-05-10 장내매도 -1,000"),
        (2, "성명 생년월일 또는 사업자등록번호 주식수"), (2, "(주)가나 134-81-32459 1,000"), (2, "홍길동 800101 500"),
        (3, "NO 원 고 피 고 소송내용"), (3, "1 홍길동 가나건설 하자보수금"),
        (4, "직원 고용 현황 120명"), (4, "기간제 10명"),
    ]
    assert tables_about_people(rows) == {1, 3}


def test_a_day_later_than_the_analysis_day_is_a_plan():
    text = "결정일 2019-03-19 납입일 2019년 03월 21일 만기일 2024.3.21 기간 2019-03-21 ~ 2019-03-20 사업자등록번호 134-81-32459 지분율 45.27.3 금액 110,000,000,000"
    assert days_after(text, "2019-03-20") == ["2019-03-21", "2024-03-21"]
    assert days_after(text, "2024-03-21") == [] and days_after("2019-02-30 및 2019.13.01", "2019-01-01") == []
