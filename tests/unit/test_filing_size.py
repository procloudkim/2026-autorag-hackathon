"""How large a filing's decision or event is, read from the facts of its tables."""

from decimal import Decimal

import pytest

from riskgraph.domain.filing_size import RULES, size_of as size_with_title, won
from riskgraph.domain.table_facts import Fact, typed


def size_of(kind, facts, title="공시 제목"):
    return size_with_title(kind, title, facts)


def form(*lines):
    """The facts of one form, each line written as the names from the outer group inwards and the value."""
    return [Fact(0, row, tuple(names), None, None, text, *typed(text, names[-1])) for row, (*names, text) in enumerate(lines)]


@pytest.mark.parametrize("value, text", [
    ("1234567890000", "1.23조 원"), ("66543000000", "665억 원"), ("5234567890", "52.3억 원"), ("5000000000", "50억 원"), ("250000000", "2.5억 원"),
    ("100000000", "1억 원"), ("99999999", "1억 원"), ("99994999999", "1,000억 원"), ("999950000000", "1조 원"), ("52340000", "5,234만 원"), ("8000000", "800만 원"),
    ("9500", "9,500원")])
def test_an_amount_is_shortened_to_three_digits_and_a_unit(value, text):
    assert won(Decimal(value)) == text


def guarantee(amount="5,000,000,000", equity="41,322,314,050", ratio="12.1", group="4. 채무보증내역"):
    return form([group, "채무보증금액(원)", amount], [group, "자기자본(원)", equity], [group, "자기자본대비(%)", ratio])


def test_an_amount_comes_with_the_ratio_the_filing_states():
    assert size_of("debt_guarantee", guarantee()) == "50억 원(자기자본의 12.1%)"
    assert size_of("debt_guarantee", guarantee(ratio="12.10", group="3. 채무 보증내역&cr")) == "50억 원(자기자본의 12.1%)"
    lending = form(["2. 금전대여 내역", "대여금액 (원)", "9,000,000,000"], ["2. 금전대여 내역", "- 자기자본(원)", "136,530,503,000"],
                   ["2. 금전대여 내역", "- 자기자본 대비(%)", "6.59"])
    assert size_of("lending", lending) == "90억 원(자기자본의 6.59%)"
    lost = form(["3. 당해 거래처에 대한 매출액 (원)", "14,485,063,395"], ["- 최근 사업연도 매출액(원)", "166,611,283,201"], ["- 매출액 대비 (%)", "8.6"])
    assert size_of("customer_loss", lost) == "해당 거래처에서 올린 매출액 145억 원(전체 매출액의 8.6%)"
    stopped = form(["2. 영업정지내역", "영업정지금액(원)", "61,235,000,000"], ["2. 영업정지내역", "최근매출총액(원)", "537,149,122,807"],
                   ["2. 영업정지내역", "매출액 대비(%)", "11.4"])
    assert size_of("business_suspension", stopped) == "해당 영업의 매출액 612억 원(전체 매출액의 11.4%)"


@pytest.mark.parametrize("ratio, kept", [("12", True), ("12.1", True), ("12.10", True), ("12.11", False), ("13", True), ("21.1", False), ("1.21", False), ("-", False)])
def test_a_ratio_that_is_not_the_amount_over_its_base_is_left_out(ratio, kept):
    # 5,000,000,000 of 41,322,314,050 is 12.1000...%; written shorter it may be rounded or cut off
    text = size_of("debt_guarantee", guarantee(ratio=ratio))
    assert (text != "50억 원", text.startswith("50억 원")) == (kept, True)


def test_an_amount_that_is_missing_or_zero_gives_no_size():
    assert [size_of("debt_guarantee", guarantee(amount=amount)) for amount in ("-", "0")] == ["", ""]
    assert size_of("debt_guarantee", []) == size_of("control_dispute", guarantee()) == size_of("rights_issue", guarantee()) == ""


def bond(amount="5,000,000,000", shares="4,000,000", price="1,250", ratio="12.34", purpose=None):
    return form(["2. 사채의 권면(전자등록)총액 (원)", amount], ["4. 자금조달의 목적", "운영자금 (원)", purpose or amount], ["9. 전환에 관한 사항", "전환가액 (원/주)", price],
                ["9. 전환에 관한 사항", "전환에 따라 발행할 주식", "주식수", shares], ["9. 전환에 관한 사항", "전환에 따라 발행할 주식", "주식총수 대비 비율(%)", ratio])


def test_a_convertible_bond_tells_what_part_of_the_shares_it_can_become():
    assert size_of("convertible_bond_issue", bond()) == "50억 원(모두 주식으로 바꾸면 새 주식은 주식 총수의 12.34%)"
    assert size_of("convertible_bond_issue", bond(shares="3,999,997")) == "50억 원(모두 주식으로 바꾸면 새 주식은 주식 총수의 12.34%)"  # a last share is not split
    assert size_of("convertible_bond_issue", bond(shares="2,000,000")) == "50억 원"  # the ratio is for half of the bond only
    assert size_of("convertible_bond_issue", bond(shares="-")) == "50억 원"
    assert size_of("convertible_bond_issue", bond(amount="-")) == ""


def test_a_bond_amount_that_the_other_numbers_of_the_filing_contradict_is_left_out():
    assert size_of("convertible_bond_issue", bond(amount="500,000,000,000", shares="24,000,000", purpose="30,000,000,000")) == ""  # one filer did this
    for one_witness in (bond(purpose="-"), bond(purpose="30,000,000,000"), bond(shares="-"), bond(shares="-", purpose="-")):
        assert size_of("convertible_bond_issue", one_witness).startswith("50억 원")


@pytest.mark.parametrize("before, kept", [("32,414,910", True), ("28,414,910", True), ("324,149,100", False), ("-", True)])
def test_a_bond_ratio_that_the_shares_in_issue_contradict_is_left_out(before, kept):
    # 4,000,000 new shares are 12.34% of 32,414,910, and of 28,414,910 with the new ones counted in
    text = size_of("convertible_bond_issue", [*bond(), *form(["기발행주식 총수(주) (C)", before])])
    assert text == ("50억 원(모두 주식으로 바꾸면 새 주식은 주식 총수의 12.34%)" if kept else "50억 원")


def test_a_bond_ratio_of_exactly_100_needs_the_shares_in_issue_to_confirm_it():
    # some write 100 because the whole bond can be converted
    assert size_of("convertible_bond_issue", bond(ratio="100")) == "50억 원"
    assert size_of("convertible_bond_issue", [*bond(ratio="100"), *form(["기발행주식 총수(주) (C)", "4,000,000"])]).endswith("주식 총수의 100%)")


def test_a_rights_issue_adds_up_what_the_money_is_for_and_sets_the_new_shares_against_the_old():
    shares = [["1. 신주의 종류와 수", "보통주식 (주)", "6,000,000"], ["1. 신주의 종류와 수", "기타주식 (주)", "-"],
              ["3. 증자전&cr;발행주식총수 (주)", "보통주식 (주)", "16,009,994"], ["3. 증자전&cr;발행주식총수 (주)", "기타주식 (주)", "-"]]
    purposes = [["4. 자금조달의 목적", "시설자금 (원)", "-"], ["4. 자금조달의 목적", "운영자금 (원)", "67,613,000,000"],
                ["4. 자금조달의 목적", "채무상환자금 (원)", "19,267,000,000"]]
    assert size_of("rights_issue", form(*shares, *purposes)) == "869억 원(새 주식은 기존 주식 수의 37.48%)"
    assert size_of("rights_issue", form(*purposes)) == "869억 원"
    assert size_of("rights_issue", form(purposes[0])) == ""
    tiny = [["1. 신주의 종류와 수", "보통주식 (주)", "5"], shares[2]]
    assert size_of("rights_issue", form(*tiny, purposes[2])) == "193억 원"  # 0% would read as no new shares at all


@pytest.mark.parametrize("prices, kept", [(["14,480"], True), (["16,000"], True), (["6,000,000"], False), (["500"], False), (["-"], True), (["13,000", "16,000"], True)])
def test_the_new_shares_of_an_issue_are_told_only_when_the_price_does_not_contradict_them(prices, kept):
    # 86,880,000,000 won for 6,000,000 shares is 14,480 a share
    issue = form(["1. 신주의 종류와 수", "보통주식 (주)", "6,000,000"], ["3. 증자전 발행주식총수 (주)", "보통주식 (주)", "16,009,994"],
                 ["4. 자금조달의 목적", "운영자금 (원)", "86,880,000,000"], *(["6. 신주 발행가액", name, "보통주식 (원)", price] for name, price in zip(("확정발행가", "예정발행가"), prices)))
    assert size_of("rights_issue", issue) == ("869억 원(새 주식은 기존 주식 수의 37.48%)" if kept else "869억 원")


@pytest.mark.parametrize("before", ["6,000,000", "86,880,000,000", "160,099,940,000"])
def test_the_ratio_of_an_issue_is_left_out_when_the_old_shares_repeat_another_number_or_are_money(before):
    issue = form(["1. 신주의 종류와 수", "보통주식 (주)", "6,000,000"], ["3. 증자전 발행주식총수 (주)", "보통주식 (주)", before], ["4. 자금조달의 목적", "운영자금 (원)", "86,880,000,000"])
    assert size_of("rights_issue", issue) == "869억 원"


def test_an_issue_with_an_amount_that_cannot_be_read_has_no_total():
    issue = form(["4. 자금조달의 목적", "운영자금 (원)", "30,789,306,700"], ["4. 자금조달의 목적", "채무상환자금 (원)", "1 9,210,693,300"], ["4. 자금조달의 목적", "기타자금 (원)", "-"])
    assert size_of("rights_issue", issue) == ""


@pytest.mark.parametrize("allotted, text", [(("4,000,000", "2,000,000"), "새 주식은 기존 주식 수의 37.48%"), (("4,000,000",), ""), ((), "")])
def test_the_new_shares_are_told_when_the_receivers_get_all_of_them(allotted, text):
    def issue(money, price):
        return form(["1. 신주의 종류와 수", "보통주식 (주)", "6,000,000"], ["3. 증자전 발행주식총수 (주)", "보통주식 (주)", "16,009,994"],
                    ["4. 자금조달의 목적", "운영자금 (원)", money], ["6. 신주 발행가액", "보통주식 (원)", price])

    receivers = [Fact(1, row, (), f"받는 곳 {row}", "배정주식수 (주)", shares, *typed(shares, "배정주식수 (주)")) for row, shares in enumerate(allotted)]
    assert size_of("rights_issue", [*issue("-", "500"), *receivers]) == text
    # and they settle it when the filer wrote the shares in place of the price
    assert size_of("rights_issue", [*issue("86,880,000,000", "6,000,000"), *receivers]) == (f"869억 원({text})" if text else "869억 원")


def test_a_change_of_control_tells_the_stakes():
    change = form(["1. 변경내용", "변경전", "소유비율(%)", "14.17"], ["1. 변경내용", "변경후", "소유비율(%)", "32.05"])
    assert size_of("controlling_shareholder_change", change) == "새 최대주주 지분율 32.05%(이전 최대주주 14.17%)"
    assert size_of("controlling_shareholder_change", change[:1]) == ""
    sold = form(["2. 계약 내역", "양수도 대금(원)", "63,399,800,000"], ["- 예정 소유비율(%)", "24.72"])
    assert size_of("share_transfer_contract", sold) == "주식 대금 634억 원, 새 최대주주의 예정 지분율 24.72%"


@pytest.mark.parametrize("left, pledged, text", [
    ("2.96", "3,300,000", "최대주주 지분율 22.51%, 담보권을 모두 실행하면 남는 지분율 2.96%"), ("0.00", "3,800,000", "최대주주 지분율 22.51%, 담보권을 모두 실행하면 남는 지분율 0%"),
    ("-", "3,800,000", "최대주주 지분율 22.51%, 담보권을 모두 실행하면 남는 지분율 0%"),  # a filer who pledged every share writes a dash for the rest
    ("-", "3,300,000", ""), ("-", "-", ""), ("2.96", "-", ""),
    ("19.55", "3,300,000", ""), ("22.51", "3,800,000", "")])  # some write the pledged part, or the stake of today, where the rest belongs
def test_a_pledge_tells_what_would_be_left_of_the_stake_when_the_share_counts_agree(left, pledged, text):
    assert size_of("controlling_stake_pledged", form(
        ["- 공시일 현재", "소유 주식 수(주)", "3,800,000"], ["- 공시일 현재", "지분율(%)", "22.51"], ["- 담보권 전부 실행시", "지분율(%)", left],
        ["4. 담보제공 내역", "누적 담보제공 주식 총수(주)", pledged])) == text


def reduction(ratio, before="10,000,000", after="1,000,000", shares="보통주식", capital=("5,000,000,000", "5,000,000,000")):
    counts = [Fact(0, 9, ("4. 감자전후 발행주식수",), f"{shares}(주)", column, text, *typed(text, column))
              for column, text in (("감자전 (주)", before), ("감자후 (주)", after))]
    return [*form(["5. 감자비율", f"{shares} (%)", ratio], ["3. 감자전후 자본금", *capital]), *counts]


@pytest.mark.parametrize("facts, text", [
    (reduction("90.00"), "감자비율 90%"), (reduction("90.3"), "감자비율 90.3%"), (reduction("90", shares="보통주"), "감자비율 90%"),  # 보통주: the older form
    (reduction("24.81", after="7,519,000", shares="기타주식"), "감자비율 24.81%(우선주 등 기타주식)"), (reduction("100", after="-"), "감자비율 100%"),
    (reduction("80", after="10,000,000", capital=("5,000,000,000", "1,000,000,000")), "감자비율 80%"),  # the par value falls and the shares stay
    (reduction("0.17", before="987,623", after="805,603", shares="기타주식", capital=("22,000,000,000", "21,962,600,000")), ""),  # the whole capital falls by it
    (reduction("10"), ""), (reduction("90", after="8,124,000"), ""), (reduction("200"), ""), (reduction("-"), "")])
def test_a_reduction_ratio_is_told_when_the_shares_or_the_capital_fall_by_it(facts, text):
    # some filers write what is left (10 for 90), and some the ratio that only the largest shareholder's shares are merged at
    assert size_of("capital_reduction", facts) == text


def test_a_penalty_is_told_in_points_and_money():
    penalty = [["5. 부과벌점 현황", "부과벌점", "5.0"], ["5. 부과벌점 현황", "누계벌점", "8.0"], ["6. 공시위반제재금(원)", "8,000,000"]]
    assert size_of("unfaithful_disclosure", form(*penalty)) == "벌점 5점, 제재금 800만 원"
    assert size_of("unfaithful_disclosure", form(penalty[0], ["6. 공시위반제재금(원)", "-"])) == "벌점 5점"
    assert size_of("unfaithful_disclosure", form(penalty[2])) == "제재금 800만 원"


def confirmed(told, amount="-"):
    group = "2. 횡령 등 금액"
    return form(["1. 사실확인 내용", told], [group, "사실확인금액(원)", amount], [group, "자기자본(원)", "41,322,314,050"], [group, "자기자본대비(%)", "12.1"])


@pytest.mark.parametrize("told, text", [
    ("1. 대상자 : 전 대표이사 2. 판결내용 : 무죄", "무죄"), ("결과 : 불송치 (혐의 없음)", "불송치"), ("무 혐의 통보", "혐의없음"), ("공소 기각 결정 확정", "공소기각"),
    ("결과 : 징역 2년 - 판결 중 횡령, 배임에 대한 내용 : 무죄", ""),  # "무죄" alone would hide the sentence for another crime
    ("특정경제범죄 배임 : 무죄, 업무상배임 : 유죄", ""), ("갑 : 혐의없음, 을 : 불구속구공판", ""), ("검찰 송치, 일부 무혐의", ""), ("항소기각으로 원심 유지", ""),
    ("갑 : 혐의없음, 을 : 불구속 공판", ""), ("횡령 : 약식명령 청구, 배임 : 불기소", ""), ("갑 : 기소, 을 : 불기소", ""), ("일부 무죄, 피고인 항소", ""), ("무죄, 금고 1년에 선고유예", ""),
    ("원심판결 중 무죄 부분을 파기", ""), ("무죄 판결을 파기환송", ""), ("파기환송심 판결 : 무죄", "무죄"), ("2020년 2월 7일 부산지방법원 판결 : 무죄", "무죄"), ("새마을금고 대출 건 : 무죄", "무죄")])
def test_a_confirmed_case_without_an_amount_tells_an_outcome_only_when_nobody_was_found_guilty(told, text):
    assert size_of("embezzlement_confirmed", confirmed(told)) == text
    assert size_of("embezzlement_confirmed", confirmed(told, "5,000,000,000")) == "50억 원(자기자본의 12.1%)"


def test_the_amount_of_an_allegation_says_that_it_is_alleged():
    # a later notice of the same kind may tell an acquittal, and the page must not make the amount look like a fact
    alleged = form(["2. 횡령 등 금액", "발생금액(원)", "5,000,000,000"], ["2. 횡령 등 금액", "자기자본(원)", "41,322,314,050"], ["2. 횡령 등 금액", "자기자본대비(%)", "12.10"])
    assert size_of("embezzlement_suspected", alleged) == "혐의 금액 50억 원(자기자본의 12.1%)"


def test_a_filing_about_a_subsidiary_states_the_ratio_to_the_equity_of_the_subsidiary():
    facts = confirmed("판결내용 : 유죄", "5,000,000,000")
    assert size_of("embezzlement_confirmed", facts, "횡령ㆍ배임사실확인 (자회사의 주요경영사항)") == "50억 원(자회사 자기자본의 12.1%)"


def test_every_kind_with_a_size_is_a_kind_of_the_public_lookup():
    from riskgraph.domain.disclosure_history import KINDS

    assert set(RULES) < set(KINDS)
