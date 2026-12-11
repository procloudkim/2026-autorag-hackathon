from collections import Counter

import pytest

from riskgraph.domain.retrieval_eval import (
    Chunk, bigrams, bm25, covered, eligible, recall, reciprocal_rank, rrf, words,
)


def chunk(chunk_id, text, document="D1", section="s", start=None, published="2023-08-18"):
    return Chunk(chunk_id, document, section, start, text, published)


def test_words_keep_hangul_latin_and_digit_runs():
    assert words("PF보증 13,256,667주 (합계)") == ["pf보증", "13", "256", "667주", "합계"]


def test_bigrams_split_hangul_runs_and_keep_other_runs_whole():
    assert bigrams("담보계약 PF 667주") == ["담보", "보계", "계약", "pf", "667", "주"]


def test_bm25_prefers_the_rare_query_term_and_drops_zero_scores():
    counts = {"a": Counter(["담보", "주식"]), "b": Counter(["주식", "주식"]), "c": Counter(["공시"])}
    assert bm25(["담보", "주식"], counts, ["a", "b", "c"]) == ["a", "b"]


def test_bm25_statistics_ignore_documents_outside_the_eligible_set():
    counts = {"a": Counter(["담보"]), "b": Counter(["담보"]), "future": Counter(["담보", "담보"])}
    assert bm25(["담보"], counts, ["a", "b"]) == ["a", "b"]


def test_rrf_rewards_agreement_between_rankings():
    assert rrf([["x", "y", "z"], ["y", "x", "w"], ["y"]])[0] == "y"


def test_published_on_the_as_of_day_is_eligible_and_the_next_day_is_not():
    assert eligible("2023-08-18", "2023-08-18")
    assert not eligible("2023-08-19", "2023-08-18")


def test_need_is_covered_only_by_the_whole_quote_in_the_same_document():
    need = [("D1", "합계(주식등의 수) 13,256,667")]
    assert covered(need, [chunk("c1", "… 합계(주식등의  수) 13,256,667 합계(비율) 28.52")])
    assert not covered(need, [chunk("c2", "합계(주식등의 수) 12,791,667")])
    assert not covered(need, [chunk("c3", "합계(주식등의 수) 13,256,667", document="D2")])


def test_need_split_across_adjacent_windows_is_covered_when_both_are_retrieved():
    need = [("D1", "합계(주식등의 수) 13,256,667")]
    left, right = chunk("w0", "… 합계(주식등의 수) 13,2", start=0), chunk("w1", "56,667 합계(비율)", start=19)
    assert covered(need, [right, left])
    assert not covered(need, [left])
    assert not covered(need, [left, chunk("other", "56,667 합계(비율)", section="t", start=19)])


def test_any_alternative_document_covers_the_need():
    need = [("KIND-1", "발행금액 1,100억"), ("DART-1", "발행금액 1,100억")]
    assert covered(need, [chunk("c", "권면총액 발행금액 1,100억 원", document="DART-1")])


def test_recall_counts_needs_covered_within_the_first_k_chunks():
    gold = [[("D1", "표지 보고자")], [("D1", "합계 13,256,667")]]
    ranked = [chunk("a", "무관"), chunk("b", "표지 보고자 대양금속"), chunk("c", "합계 13,256,667")]
    assert recall(gold, ranked, 2) == pytest.approx(0.5)
    assert recall(gold, ranked, 3) == pytest.approx(1.0)


def test_reciprocal_rank_uses_the_first_chunk_that_covers_any_need():
    gold = [[("D1", "합계 13,256,667")]]
    ranked = [chunk("a", "무관"), chunk("b", "합계 13,256,667")]
    assert reciprocal_rank(gold, ranked, 10) == pytest.approx(0.5)
    assert reciprocal_rank(gold, ranked, 1) == 0
