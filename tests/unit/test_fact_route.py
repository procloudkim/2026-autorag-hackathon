import pytest

from riskgraph.domain.fact_route import asks_pledged_total, names_only_the_whole_pledge, route


def entry(item, row_key=None, column=None, form="타인에대한채무보증결정"):
    return {"base_form": form, "item_path": item, "row_key": row_key, "column_name": column}


ENTRIES = [entry("2. 채권자"), entry("4. 채무보증내역 > 채무보증금액(원)"), entry("4. 채무보증내역 > 자기자본대비(%)"),
           entry("", "1", "주식등의 수", form="주식등의대량보유상황보고서(일반)")]


def test_the_item_sharing_the_most_wording_with_the_question_comes_first():
    assert route("가나의 채무보증금액은 얼마인가요?", ENTRIES)[0] == ENTRIES[1]
    assert route("대량보유상황보고서 1번 계약의 주식등의 수", ENTRIES)[0] == ENTRIES[3]


def test_when_asks_for_a_day_and_how_much_for_a_number():
    kind = entry("2. 지정예고 유형", form="불성실공시법인지정예고")
    day = entry("4. 예고일자", form="불성실공시법인지정예고") | {"has_day": True}
    fine = entry("5. 부과벌점", form="불성실공시법인지정예고") | {"has_number": True}
    assert route("불성실공시법인 지정예고 유형은?", [kind, day, fine])[0] == kind
    assert route("불성실공시법인 지정예고는 언제였나요?", [kind, day, fine]) == [day]
    assert route("불성실공시법인 지정예고로 받은 벌점은 얼마인가요?", [kind, day, fine]) == [fine]
    assert route("불성실공시법인 지정예고 유형은 언제 정했나요?", [kind, fine])[0] == kind  # no item has a day: none is left out


def test_only_the_best_few_candidates_are_offered():
    assert len(route("채무보증", ENTRIES, top=2)) == 2


def test_a_question_sharing_no_wording_with_any_item_is_left_unanswered():
    assert route("오늘 날씨", ENTRIES) == []


@pytest.mark.parametrize("question", [
    "나법인이 담보로 맡긴 가나 주식은 모두 몇 주인가요?", "가나의 담보 주식 수 합계는?", "담보로 제공된 가나 주식은 총 몇 주입니까?",
    "나법인이 담보로 제공한 가나 주식의 합계는 몇 주인가요?", "근질권이 설정된 가나 주식은 전부 몇 주야?",
    "가나의 담보 주식 총수는 몇 주인가요?", "담보로 맡긴 가나 주식의 총합은 몇 주인가요?", "담보로 맡긴 주식은 몇 주인가요?",
    "담보로 맡긴 가나 주식은 모두 몇 주 인가요?", "가나 주식 수 가운데 담보 주식 수는 몇 주인가요?",
    "담보로 맡긴 주식의 합계는?", "담보주식 합계", "주식담보계약의 총주식수는?", "담보로 맡긴 주식은 모두 몇주인가요",
    "가나 주식 중 담보로 맡긴 주식은 전부 몇 주예요?", "최대주주인 나법인이 담보로 맡긴 가나 주식은 모두 몇 주일까?",
])
def test_the_whole_pledge_is_recognised_in_plain_wording(question):
    assert asks_pledged_total(question) and names_only_the_whole_pledge(question, "가나", "나법인", "최대주주")


@pytest.mark.parametrize("question", [
    "가나의 발행주식 총수는 몇 주인가요?", "나법인이 보유한 가나 주식은 모두 몇 주인가요?", "전환청구로 나올 주식은 모두 몇 주인가요?",
    "담보로 맡긴 주식의 계약 상대방은 모두 누구인가요?", "담보 계약은 모두 몇 건인가요?", "주식담보대출 합계는 얼마인가요?",
    "8월 10일 대여에 담보로 잡은 주식이 대량보유보고의 전체 계약 수량인가요?", "가나의 주식 담보 제공 계약과 관련된 차입금 전체 규모는 얼마인가요?",
])
def test_other_share_counts_are_not_taken_for_the_pledged_total(question):
    assert not asks_pledged_total(question)


@pytest.mark.parametrize("question", [
    "대구은행에 담보로 맡긴 가나 주식은 모두 몇 주인가요?", "8월 10일에 담보로 맡긴 가나 주식은 모두 몇 주인가요?",
    "새로 담보로 맡긴 가나 주식은 모두 몇 주인가요?", "담보로 맡기지 않은 가나 주식은 모두 몇 주인가요?",
    "담보에서 풀린 가나 주식은 모두 몇 주인가요?", "가나가 담보로 맡긴 주식은 모두 몇 주인가요?",
    "다법인이 담보로 맡긴 가나 주식은 모두 몇 주인가요?", "담보로 맡긴 나법인 주식은 모두 몇 주인가요?",
    "담보로 맡긴 가나 주식은 모두 몇 주이고 비율은 얼마인가요?", "담보로 맡긴 가나 주식 수는 전체 주식의 얼마인가요?",
    "담보 주식 수는 전체 주식의 몇 %?", "가나 주식 수, 담보 주식 수는?", "총 주식 수 - 담보 주식 수는?",
    "가나 주식은 몇 주인가요? 담보로 맡긴 주식은 몇 주인가요?", "나법인은 담보로 잡힌 주식이 모두 몇 주인가요?",
    "가나 담보로 맡긴 주식은 모두 몇 주인가요?", "가나 계약의 담보로 제공한 주식은 모두 몇 주인가요?",
    "나법인이 가나에 담보로 맡긴 주식은 모두 몇 주인가요?", "최대주주가 담보로 맡긴 가나 주식은 모두 몇 주인가요?",
    "가나 주식 총수는 몇 주인가요 담보로 맡긴 주식은 몇 주인가요?", "담보 주식 수 가나 주식 총수는?", "담보 주식 수는 전체 주식의 몇?",
    "가나 주식은 몇 주 담보 주식은?", "담보 주식 총수 가나 주식은?", "가나 주식은 몇 주 담보는?",
])
def test_a_condition_the_rule_cannot_read_never_gets_the_whole_total(question):
    assert asks_pledged_total(question) and not names_only_the_whole_pledge(question, "가나", "나법인")
