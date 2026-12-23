import pytest

from riskgraph.adapters.autorag_hybrid import verified_hybrid
from riskgraph.application.analysis import Evidence
from riskgraph.application.retrieval_comparison import candidate_pool


def pool():
    return candidate_pool([
        Evidence("source", "document", "표", "2023-06-30", "https://example.test", "본문",
                 "보증 금액", {"a": "가나"}, "risk"),
    ], "가나", "2023-06-30")


def reply():
    return {"engine": "@autorag/librarian@2.17.2", "minsync": "0.7.10", "digest": pool().digest,
            "hits": [{"id": "p001", "score": 0.032786883, "vectorRank": 1, "vectorScore": 0.812,
                      "bm25Rank": 1, "bm25Score": 2.34}]}


def test_measured_hybrid_needs_the_actual_engine_and_the_same_indexed_text():
    good = reply()
    assert verified_hybrid(good, pool()) == good["hits"]
    for field, wrong in [("engine", "minsync-bm25"), ("minsync", "0.7.9"), ("digest", "different")]:
        with pytest.raises(ValueError):
            verified_hybrid({**good, field: wrong}, pool())


@pytest.mark.parametrize("change", [
    {"id": "p002"}, {"vectorRank": 0}, {"vectorRank": True}, {"bm25Rank": 2},
    {"vectorScore": float("nan")}, {"bm25Score": -1.0}, {"score": 1/61},
])
def test_ineligible_or_unverifiable_hits_are_not_hybrid_evidence(change):
    trace = reply()
    trace["hits"][0].update(change)
    with pytest.raises(ValueError):
        verified_hybrid(trace, pool())


def test_fallback_and_missing_results_cannot_impersonate_hybrid():
    trace = reply()
    hit = trace["hits"][0]
    for hits in ([], [hit, hit], [{"id": "p001", "score": 1/61, "vectorRank": 1, "vectorScore": 0.7}],
                 [{"id": "p001", "score": 1/61, "bm25Rank": 1, "bm25Score": 1.5}]):
        with pytest.raises(ValueError):
            verified_hybrid({**trace, "hits": hits}, pool())


def test_same_lexical_scores_have_a_fixed_tie_break_before_fusion():
    from riskgraph.adapters.autorag_hybrid import stable_ranking

    first = [
        {"id": "p030", "score": 0.02605042, "vectorRank": 25, "vectorScore": 0.323,
         "bm25Rank": 10, "bm25Score": 1.7804384},
        {"id": "p027", "score": 0.025712414, "vectorRank": 26, "vectorScore": 0.317,
         "bm25Rank": 11, "bm25Score": 1.7804384},
    ]
    second = [{**first[1], "bm25Rank": 10, "score": 0.025913622},
              {**first[0], "bm25Rank": 11, "score": 0.025849212}]
    stable = stable_ranking(first)
    assert stable == stable_ranking(second)
    assert [h["id"] for h in stable] == ["p027", "p030"]
    assert stable[0]["score"] == pytest.approx(0.025913622)
    assert first[0]["bm25Rank"] == 10


def test_channel_scores_must_agree_with_rank_before_ties_can_be_resolved():
    from riskgraph.application.retrieval_comparison import CandidatePool

    candidate = pool().spans["p001"]
    two = CandidatePool({"p001": candidate, "p002": candidate})
    second = {"id": "p002", "score": 2/62, "vectorRank": 2, "vectorScore": 0.77, "bm25Rank": 2, "bm25Score": 1.7}
    response = {**reply(), "digest": two.digest, "hits": [reply()["hits"][0], second]}
    assert verified_hybrid(response, two) == response["hits"]
    for field, higher in [("bm25Score", 3.0), ("vectorScore", 0.9)]:
        with pytest.raises(ValueError):
            verified_hybrid({**response, "hits": [reply()["hits"][0], {**second, field: higher}]}, two)
