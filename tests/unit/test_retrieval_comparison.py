from dataclasses import replace

import pytest

from riskgraph.application.analysis import Evidence
from riskgraph.application.retrieval_comparison import candidate_pool


def span(name="A-RISK", text="발행 예정", day="2023-06-30", company="가나"):
    return Evidence(name, f"doc-{name}", "공시", day, "https://example.test/report", "본문",
                    text, {"firm": company}, "risk", "f" * 64, 0, len(text))


def test_future_disclosures_cannot_displace_hits_or_change_statistics_before_ranking():
    first = span()
    later = [span(str(i), "납입 결과", "2023-07-01") for i in range(60)]
    pool = candidate_pool([first], "가나", "2023-06-30")
    mixed = candidate_pool([*later, span("X", company="다라"), first], "가나", "2023-06-30")
    assert mixed == pool
    assert pool.texts == {"p001": "발행 예정"}
    assert candidate_pool([first, later[0]], "가나", "2023-07-01").digest != pool.digest


@pytest.mark.parametrize("invalid", [
    [span(), replace(span(), document_id="different")],
    [span(text="")],
    [span(str(i)) for i in range(61)],
    [span(day="2023-02-29")],
])
def test_corrupt_or_oversized_scope_cannot_be_ranked(invalid):
    with pytest.raises(ValueError):
        candidate_pool(invalid, "가나", "2023-06-30")


class Retrieval:
    def keyword(self, question, pool):
        return [{"id": key, "score": 1} for key in pool.texts]

    def vector(self, question, pool):
        return [{"id": key, "score": 1/(i+1)} for i, key in enumerate(pool.texts)]

    def hybrid(self, question, pool):
        return self.vector(question, pool)[::-1]


class NoPaths:
    def paths(self, company, cutoff, allowed, seeds):
        return []

    def dated(self, paths, cutoff, allowed):
        return paths


def test_retrieve_uses_one_hybrid_origin_and_retains_zero_path_results():
    from riskgraph.application.retrieval_comparison import retrieve

    sources = [span(str(i), f"계약 {i}") for i in range(12)]
    result = retrieve(sources, "가나", "2023-06-30", "계약은?", Retrieval(), NoPaths())
    by_arm = result["arms"]
    assert set(by_arm) == {"B0", "B1", "B2", "E1", "E2"}
    assert len(result["eligible"]) == 12
    assert by_arm["B0"]["ranked"] == by_arm["B1"]["ranked"] == list(result["eligible"].values())[:10]
    assert by_arm["B2"]["ranked"] == list(result["eligible"].values())[::-1][:10]
    assert by_arm["B2"]["ranked"] == by_arm["E1"]["ranked"] == by_arm["E2"]["ranked"]
    assert by_arm["B2"]["origin"] == by_arm["E1"]["origin"] == by_arm["E2"]["origin"]
    assert by_arm["E1"]["status"] == by_arm["E2"]["status"] == "no_path"


def test_graph_sees_only_the_first_four_seeds_once_and_both_arms_share_the_result():
    from riskgraph.application.retrieval_comparison import retrieve
    from riskgraph.domain.risk_paths import Step

    sources = [span(str(i), f"계약 {i}") for i in range(15)]
    issued = []
    ordered = [s.evidence_id for s in candidate_pool(sources, "가나", "2023-06-30").spans.values()][::-1]

    class Paths(NoPaths):
        def paths(self, company, cutoff, allowed, seeds):
            issued.append(seeds)
            return [(Step("first", seeds[1], cutoff),
                     Step("expired", ordered[-1], cutoff, valid_to=cutoff))]

    report = retrieve(sources, "가나", "2023-06-30", "계약은?", Retrieval(), Paths())
    assert issued == [ordered[:4]]
    assert report["arms"]["E1"]["ranked"][:2] == [ordered[1], ordered[-1]]
    assert report["arms"]["E2"]["ranked"] == ordered[:10]
    assert report["paths"][0][1]["valid_to"] == "2023-06-30"
    assert report["arms"]["E2"]["excluded"][0]["reason"] == "expired"
    assert report["arms"]["E1"]["status"] == "ok" and report["arms"]["E2"]["status"] == "no_path"


def test_no_eligible_material_never_runs_an_unscoped_search():
    from riskgraph.application.retrieval_comparison import retrieve

    class Unreachable:
        def fail(self, *args, **kwargs):
            pytest.fail("unexpected retrieval")
        keyword = vector = hybrid = paths = dated = fail

    result = retrieve([span()], "가나", "2023-06-29", "납입?", Unreachable(), Unreachable())
    assert len(result["arms"]) == 5
    assert all(arm["status"] == "no_evidence" and arm["ranked"] == [] for arm in result["arms"].values())


def test_graph_failure_does_not_impersonate_a_successful_search_with_no_paths():
    from riskgraph.application.analysis import GraphLineageMismatch
    from riskgraph.application.retrieval_comparison import retrieve

    class Broken(NoPaths):
        def paths(self, *args, **kwargs):
            raise GraphLineageMismatch("private detail")

    report = retrieve([span()], "가나", "2023-06-30", "계약?", Retrieval(), Broken())
    assert report["arms"]["B2"]["ranked"] == ["A-RISK"]
    assert "private detail" not in str(report)
    for arm in ("E1", "E2"):
        assert report["arms"][arm]["status"] == "unmeasured"
        assert report["arms"][arm]["reason"] == "GraphLineageMismatch"
        assert report["arms"][arm]["ranked"] is None


@pytest.mark.parametrize("error", ["stale", "outsider", "duplicate", "missing"])
def test_bad_hybrid_preserves_baselines_and_invalidates_both_graph_arms(error):
    from riskgraph.application.retrieval_comparison import retrieve

    class Incomplete(Retrieval):
        def hybrid(self, question, pool):
            if error == "stale":
                raise ValueError("sensitive diagnostic")
            if error == "missing":
                return []
            if error == "duplicate":
                return [{"id": "p001", "score": 1}] * 2
            return [{"id": "outside", "score": 1}]

    report = retrieve([span(), span("b")], "가나", "2023-06-30", "계약?", Incomplete(), NoPaths())
    assert "sensitive" not in str(report)
    for arm in ("B0", "B1"):
        assert report["arms"][arm]["status"] == "ok"
    for arm in ("B2", "E1", "E2"):
        assert report["arms"][arm]["status"] == "unmeasured"
        assert report["arms"][arm]["ranked"] is None


def test_times_are_logged_even_when_one_baseline_fails():
    from riskgraph.application.retrieval_comparison import retrieve

    class Slow(Retrieval):
        def keyword(self, question, pool):
            raise TimeoutError()

    report = retrieve([span()], "가나", "2023-06-30", "계약?", Slow(), NoPaths())
    assert report["arms"]["B0"]["reason"] == "TimeoutError"
    assert report["arms"]["B2"]["status"] == "ok"
    assert all(row["elapsed_ms"] >= 0 for row in report["arms"].values())
    assert report["arms"]["E2"]["elapsed_ms"] >= report["arms"]["B2"]["elapsed_ms"] + report["graph_ms"]


def test_same_borrower_has_a_distinct_loan_and_guarantee_with_its_own_creditor():
    from riskgraph.application.retrieval_comparison import transaction_checks

    loan = replace(span("loan"), relations=(("가나", "ANNOUNCED_LOAN_DECISION", "대여1"),
                                            ("대여1", "NAMES_LOAN_BORROWER", "차주")))
    guarantee = replace(span("guarantee"), relations=(("가나", "ANNOUNCED_DEBT_GUARANTEE", "차주"),
                                                      ("차주", "NAMED_GUARANTEE_CREDITOR", "은행")))
    other = replace(span("other"), relations=(("가나", "ANNOUNCED_DEBT_GUARANTEE", "다른차주"),
                                              ("다른차주", "NAMED_GUARANTEE_CREDITOR", "다른은행")))
    assert transaction_checks("가나", [loan, guarantee, other]) == [
        {"loan": "loan", "guarantee": "guarantee", "borrower": "차주", "creditor": "은행"},
    ]
    assert not transaction_checks("가나", [loan, replace(guarantee, document_id=loan.document_id)])
    assert not transaction_checks("가나", [loan, other, replace(guarantee, relations=guarantee.relations[:1])])


def test_a_row_match_is_a_source_control_only_and_must_belong_to_the_same_loan():
    from riskgraph.application.retrieval_comparison import transaction_checks

    loan = replace(span("loan", "거래일자 2023-06-30"), relations=(
        ("가나", "ANNOUNCED_LOAN_DECISION", "대여1"), ("대여1", "NAMES_LOAN_BORROWER", "차주")))
    text = "최대주주인 (주)차주가 보유한 당사의 보통주식 2,000주(20%) 중 1,200주(12%)를 담보로"
    note = replace(span("note", text), document_id=loan.document_id,
                   relations=(("대여1", "DISCLOSES_NO_CONTROL_CHANGE_FOR_THIS_LOAN", "미수반"),))
    row = "2 주식회사 차주 본인 비공개 의결권있는 주식 1,200 가나 주식회사 근질권설정 2023.06.30"
    report = replace(span("pledge", row), relations=(("차주", "PLEDGES_SHARES", "가나 주식담보계약"),))
    assert transaction_checks("가나", [loan, note, report]) == [
        {"loan": "loan", "collateral": "note", "report": "pledge", "row": 2, "shares": 1200, "date": "2023-06-30"},
    ]
    assert not transaction_checks("가나", [loan, replace(note, document_id="other"), report])
    assert not transaction_checks("가나", [loan, note, replace(report, relations=())])


def test_equal_text_cannot_hide_a_different_source_or_document_version_in_the_scope_hash():
    first = span()
    def query(source):
        from riskgraph.application.retrieval_comparison import retrieve
        return retrieve([source], "가나", "2023-06-30", "계약은?", Retrieval(), NoPaths())
    result = query(first)
    assert result["digest"] == query(replace(first, document_id="different"))["digest"]
    assert result["scope_sha256"] != query(replace(first, document_id="different"))["scope_sha256"]
    assert result["scope_sha256"] != query(replace(first, original_sha256="a" * 64))["scope_sha256"]
    assert result["scope_sha256"] != query(replace(first, published_at="2023-06-29"))["scope_sha256"]
    assert result["as_of"] == "2023-06-30"
    assert result["seeds"] == [first.evidence_id]


@pytest.mark.parametrize("status,counts", [
    ("ok", [1, 1, 1, 1]), ("broken", [1, 1, 1, 0]), ("empty", [0, 0, 0, 0]),
])
def test_shared_graph_and_hybrid_calls_are_counted_once_per_query(status, counts):
    from riskgraph.application.retrieval_comparison import retrieve

    class Calls(Retrieval):
        def hybrid(self, question, pool):
            if status == "broken":
                raise TimeoutError
            return super().hybrid(question, pool)

    report = retrieve([] if status == "empty" else [span()], "가나", "2023-06-30", "계약?", Calls(), NoPaths())
    assert report["calls"] == dict(zip(("keyword", "vector", "hybrid", "graph"), counts))
