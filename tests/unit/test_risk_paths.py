import pytest

from riskgraph.domain.risk_paths import Step, contract_period, expand


@pytest.mark.parametrize("kind,label", [
    ("ANNOUNCED_DEBT_GUARANTEE", "채무보증기간"),
    ("NAMED_GUARANTEE_CREDITOR", "채무보증기간"),
    ("ANNOUNCED_LOAN_DECISION", "대여기간"),
    ("NAMES_LOAN_BORROWER", "대여기간"),
])
def test_only_explicit_contract_terms_define_the_start_and_exclusive_end(kind, label):
    text = f"거래일자 2023-06-01 {label} 시작일 2023-06-29 종료일 2024-06-29 이사회결의일 2023-06-27"
    assert contract_period(kind, text) == ("2023-06-29", "2024-06-30")
    assert contract_period(kind, "거래일자 2023-06-01") == (None, None)
    assert contract_period("HAS_MAJOR_SHAREHOLDER", text) == (None, None)


@pytest.mark.parametrize("period", [
    "대여기간 시작일 2023-07-01 종료일 2023-06-30",
    "대여기간 시작일 2023-06-29 종료일 2023-06-30 대여기간 시작일 2023-07-01 종료일 2023-07-31",
    "대여기간 시작일 20230629 종료일 2023-06-30",
    "대여기간 시작일 2023-06-29 종료일 미정",
])
def test_an_ambiguous_period_is_not_an_indefinite_contract(period):
    with pytest.raises(ValueError):
        contract_period("NAMES_LOAN_BORROWER", period)


def test_path_needs_a_top_four_seed_and_two_published_edges():
    ranked = list("abcdefghijklm")
    seed = Step("r1", "b", "2023-06-30")
    second = Step("r2", "m", "2023-06-29")
    paths = [(seed, second), (Step("r3", "f", "2023-06-30"), second)]
    result = expand(ranked, paths, "2023-06-30", temporal=False)
    assert result["ranked"] == list("bmacdefghi")
    assert result["selected"] == [["r1", "r2"]]
    future = Step("later", "c", "2023-07-01")
    for temporal in (True, False):
        earlier = expand(ranked, [(future, second)], "2023-06-30", temporal=temporal)
        assert earlier["selected"] == [] and earlier["ranked"] == ranked[:10]


def test_pair_priority_uses_seed_then_remaining_rank_then_ids_and_selects_only_four():
    def step(i):
        return Step(i, i[0], "2023-06-01")

    pairs = [(step(x), step(y)) for x, y in [("b", "j"), ("a", "g"), ("a", "f"), ("a2", "e"), ("a1", "e")]]
    report = expand(list("abcdefghijk"), pairs, "2023-06-30", temporal=False)
    assert report["selected"] == [["a1", "e"], ["a2", "e"], ["a", "f"], ["a", "g"]]
    assert report["ranked"] == list("aefgbcdhij")
    assert report["excluded"] == [{"relations": ["b", "j"], "reason": "path_budget"}]


@pytest.mark.parametrize("day,reason", [
    ("2023-06-27", "not_started"), ("2023-06-28", None),
    ("2023-06-29", None), ("2023-06-30", "expired"),
])
def test_only_temporal_expansion_uses_the_disclosed_contract_period(day, reason):
    first = Step("cover", "b", "2023-06-26")
    later = Step("terms", "c", "2023-06-26", valid_from="2023-06-28", valid_to="2023-06-30")
    paths = [(first, later)]
    ranked = list("abc")
    assert expand(ranked, paths, day, temporal=False)["ranked"] == list("bca")
    result = expand(ranked, paths, day, temporal=True)
    assert result["ranked"] == (ranked if reason else list("bca"))
    assert result["excluded"] == ([{"relations": ["cover", "terms"], "reason": reason}] if reason else [])


def test_replacement_is_effective_from_its_publication_not_the_original_contract_date():
    paths = [(Step("old", "a", "2023-06-01", replaced_at="2023-06-10"),
              Step("second", "b", "2023-06-01"))]
    assert expand(["a", "b"], paths, "2023-06-09", temporal=True)["selected"]
    assert expand(["a", "b"], paths, "2023-06-10", temporal=True)["excluded"] == [
        {"relations": ["old", "second"], "reason": "replaced"},
    ]


@pytest.mark.parametrize("left,right", [
    ("ANNOUNCED_DEBT_GUARANTEE", "NAMED_GUARANTEE_CREDITOR"),
    ("ANNOUNCED_LOAN_DECISION", "NAMES_LOAN_BORROWER"),
    ("HAS_MAJOR_SHAREHOLDER", "PLEDGES_SHARES"),
])
def test_a_shared_entity_does_not_join_different_transactions_or_holding_reports(left, right):
    from riskgraph.domain.risk_paths import connected

    first = {"kind": left, "target_id": "party", "document_id": "filing"}
    second = {"kind": right, "origin_id": "party", "document_id": "filing"}
    assert connected(first, second)
    assert not connected(first, {**second, "origin_id": "namesake"})
    assert not connected(first, {**second, "document_id": "other"})


def test_the_same_bond_can_be_disclosed_in_separate_decision_and_payment_notices():
    from riskgraph.domain.risk_paths import connected

    first = {"kind": "REPORTED_BOND_SETTLEMENT", "target_id": "bond", "document_id": "result"}
    second = {"kind": "YIELD_CONDITIONED_ON", "origin_id": "bond", "document_id": "issue"}
    assert connected(first, second)


def test_loan_collateral_requires_the_holder_quantity_lender_and_trade_date_in_one_row():
    from riskgraph.domain.risk_paths import pledge_contract

    loan = "거래일자 2023-06-30 대여금액(원) 1,500"
    note = "최대주주인 (주)차주가 보유한 당사의 보통주식 2,000주(지분율 20%) 중 1,200주(지분율 12%)를 담보로"
    row = "2 주식회사 차주 본인 비공개 의결권있는 주식 1,200 가나 주식회사 근질권설정 2023.06.30 2023.10.01 12.0 주식담보"
    wrong = row.replace("가나", "은행").replace("2 주식회사", "1 주식회사")
    assert pledge_contract("가나", "차주", loan, note, wrong + " " + row) == {
        "shares": 1200, "date": "2023-06-30", "row": 2,
    }
    for before, after in (("차주", "다른차주"), ("1,200", "2,000"), ("가나", "다가나"), ("06.30", "06.29")):
        assert pledge_contract("가나", "차주", loan, note, wrong + " " + row.replace(before, after)) is None
    assert pledge_contract("가나", "차주", loan, note, row + " " + row) is None
    assert pledge_contract("가나", "차주", loan, note.replace("차주", "다른차주"), row) is None
    assert pledge_contract("가나", "차주", "이사회결의일 2023-06-30", note, row) is None


def test_an_explicit_open_term_preserves_the_start_and_an_unreadable_end_is_distinct():
    assert contract_period("ANNOUNCED_LOAN_DECISION", "대여기간 시작일 2023-07-01 종료일 없음") == ("2023-07-01", None)
    with pytest.raises(ValueError):
        contract_period("ANNOUNCED_LOAN_DECISION", "대여기간 시작일 2023-07-01 종료일 미정")


def test_notice_requires_a_unique_explicit_reference_and_the_correct_contract_field():
    from riskgraph.domain.risk_paths import contract_notice

    def change(body):
        return contract_notice("NAMED_GUARANTEE_CREDITOR", "DART-20230701000001", body, "2023-07-10")

    text = "관련공시 접수번호 20230701000001 채무보증기간 종료일 2023-07-05"
    assert change(text) == {"valid_to": "2023-07-06"}
    assert not change(text.replace("채무보증기간", "대여기간"))
    assert not change(text + " " + text.replace("07-05", "07-01"))
    assert not change("정정대상 공시서류 접수번호 20230701000001 채무보증기간을 이 공시로 대체하지 않습니다.")


def test_an_unrepresentable_exclusive_end_is_an_invalid_contract_not_an_arithmetic_failure():
    from riskgraph.domain.risk_paths import contract_notice

    with pytest.raises(ValueError):
        contract_period("NAMES_LOAN_BORROWER", "대여기간 시작일 2023-06-30 종료일 9999-12-31")
    with pytest.raises(ValueError):
        contract_notice("NAMES_LOAN_BORROWER", "DART-20230701000001",
                        "관련공시 접수번호 20230701000001 대여기간 종료일 9999-12-31", "2023-07-11")
