"""Offline adversarial checks and an opt-in live /analyze gate for DART evidence."""

from copy import deepcopy
import os
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from grounding_contract import (
    CUTOFF, SOURCE_RULES, assert_document_prepublication, assert_etl_span, assert_grounded,
    assert_prepublication, source_ranges,
)
from riskgraph.api import create_app
from riskgraph.application.analysis import Analysis, Evidence

COVER = "YP-DART-20230818000424-COVER"
PLEDGE = "YP-DART-20230818000424-PLEDGE"
ROLE = "발행회사와의 관계 최대주주"
ISSUER = "발행회사명 영풍제지(주)"
CASE_REQUEST = {
    "company": "영풍제지", "cutoff": CUTOFF,
    "question": "DART 원문 표지에서 대양금속과 영풍제지의 관계를 원문 그대로 인용해 주세요.",
}


@pytest.fixture(scope="module")
def originals():
    return {
        COVER: f"보고자 : 주식회사 대양금속 요약정보 {ISSUER} {ROLE}",
        PLEDGE: "2. 보유주식등에 관한 계약 주식담보",
    }


@pytest.fixture
def candidate():
    return {
        "company": "영풍제지", "cutoff": CUTOFF,
        "coverage": {
            "openai": {"status": "verified", "verified_evidence": [
                {"evidence_id": COVER, "quote": f"{ISSUER} {ROLE}"},
            ]},
            "qwen": {"status": "verified", "verified_excerpt": {"evidence_id": COVER, "quote": ROLE}},
        },
        "cards": [{"generated_claims": [{"evidence_id": COVER, "quote": ROLE}]}],
    }


def test_exact_source_and_selected_subspan_pass(candidate, originals):
    assert_grounded(candidate, originals)


def test_a_claim_shown_only_among_the_selected_quotes_is_checked_too(candidate, originals):
    claim = candidate["cards"][0].pop("generated_claims")[0]
    candidate["selected"] = [claim]  # its evidence came from the search and is on no graph path
    assert_grounded(candidate, originals)
    candidate["selected"] = [{**claim, "quote": "발행회사와의 관계 특별관계자"}]
    with pytest.raises(AssertionError):
        assert_grounded(candidate, originals)


@pytest.mark.parametrize("mismatch", [
    "stitched_openai", "wrong_openai_id", "wrong_qwen_id", "unselected_exact_source",
    "unverified_qwen_field", "temporal_mismatch", "no_visible_claim",
])
def test_mismatch_is_rejected(candidate, originals, mismatch):
    mutated = deepcopy(candidate)
    openai = mutated["coverage"]["openai"]["verified_evidence"][0]
    qwen = mutated["coverage"]["qwen"]
    claim = mutated["cards"][0]["generated_claims"][0]
    if mismatch == "stitched_openai":
        openai["quote"] = f"보고자 : 주식회사 대양금속 {ROLE}"
    elif mismatch == "wrong_openai_id":
        openai["evidence_id"] = PLEDGE
    elif mismatch == "wrong_qwen_id":
        claim["evidence_id"] = PLEDGE
    elif mismatch == "unselected_exact_source":
        claim["quote"] = "보고자 : 주식회사 대양금속"
    elif mismatch == "unverified_qwen_field":
        qwen["verified_excerpt"]["quote"] = "판결로 담보 실행을 확정했다"
    elif mismatch == "temporal_mismatch":
        mutated["cutoff"] = "2023-08-17"
    else:
        mutated["cards"][0]["generated_claims"] = []
    with pytest.raises(AssertionError):
        assert_grounded(mutated, originals)


def test_dart_original_candidate_locators_and_case_cutoff():
    try:
        originals = source_ranges()
    except FileNotFoundError:
        pytest.skip("local official DART captures are not distributed")
    assert ROLE in originals[COVER] and ISSUER in originals[COVER]
    assert "주식담보" in originals[PLEDGE]
    assert set(originals) == set(SOURCE_RULES)


@pytest.mark.parametrize("valid_quote", [True, False])
def test_product_route_accepts_exact_qwen_output_and_rejects_mismatch(originals, valid_quote):
    class Ports:
        def etl(self):
            return {"status": "ready", "namespace": "verification-double", "run_id": "fixture"}

        def catalog(self, **_):
            raise AssertionError("only a question about a stored total reads the fact store")

        standing_facts = catalog

        def extract(self, evidence):
            return "responded", {"claims": [{"evidence_id": COVER, "quote": originals[COVER]}]}, None

        def evidence(self):
            return [
                Evidence(
                    COVER, "YP-DART-20230818000424", "표지", CUTOFF,
                    "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230818000424",
                    "표지", originals[COVER], {"youngpoong": "영풍제지"}, "risk",
                ),
                Evidence(
                    PLEDGE, "YP-DART-20230818000424", "계약", CUTOFF,
                    "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230818000424",
                    "제2부 2", originals[PLEDGE], {}, "risk",
                ),
            ]

        def search(self, company, question, allowed):
            return [COVER, PLEDGE], ["test-double"], False

        def paths(self, company, cutoff, allowed, seeds):
            return [{
                "entities": ["영풍제지", "대양금속", "주식담보"],
                "relations": ["HAS_MAJOR_SHAREHOLDER", "PLEDGES_SHARES"],
                "evidence_ids": [COVER, PLEDGE],
            }]

        def generate(self, company, cutoff, question, evidence):
            quote = originals[COVER] if valid_quote else originals[PLEDGE]
            return "responded", {
                "status": "supported", "claims": [{"evidence_id": COVER, "quote": quote}],
            }, None

    with TestClient(create_app(Analysis(Ports()).analyze)) as client:
        response = client.post("/analyze", json=CASE_REQUEST)
    assert response.status_code == 200
    result = response.json()
    assert result["coverage"]["openai"]["status"] == "verified"
    stage = result["coverage"]["qwen"]
    if valid_quote:
        assert stage["status"] == "verified"
        assert stage["verified_excerpt"] == {"evidence_id": COVER, "quote": originals[COVER]}
    else:
        assert stage["status"] == "unverified_output"
        assert not stage.get("verified_excerpt")
        assert not any(card.get("generated_claims") for card in result["cards"])


@pytest.mark.skipif(os.getenv("RISKGRAPH_GROUNDING_LIVE") != "1", reason="opt-in product API call")
def test_live_analyze_before_publication():
    with httpx.Client(
        base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
        timeout=120, trust_env=False,
    ) as client:
        response = client.post("/analyze", json=CASE_REQUEST | {"cutoff": "2023-08-17"})
    assert response.status_code == 200
    assert_document_prepublication(response.json())


def test_expanded_cutoff_control_allows_older_documents_only():
    earlier = {
        "company": "영풍제지", "cutoff": "2023-08-17",
        "cards": [{"citations": [{"document_id": "DART-20230810800824"}]}],
        "coverage": {"evidence": {"candidate_document_ids": ["DART-20230810800824"]}},
    }
    assert_document_prepublication(earlier)
    with pytest.raises(AssertionError):
        assert_prepublication(earlier)
    earlier["coverage"]["evidence"]["candidate_document_ids"].append("DART-20230818000424")
    with pytest.raises(AssertionError):
        assert_document_prepublication(earlier)


def test_etl_span_requires_exact_offsets_and_cutoff():
    original = "공시 원문에서 확인된 주식담보 내용"
    source = SimpleNamespace(
        published_at=CUTOFF, original_sha256="a" * 64,
        original_start=40, original_end=40 + len(original), quote=original,
    )
    quote = source.quote[4:18]
    selection = {"source_sha256": source.original_sha256, "source_span": [44, 58], "quote": quote}
    assert_etl_span(selection, source)
    for mutation in (
        {"source_span": [43, 57]}, {"source_sha256": "b" * 64}, {"quote": quote[:-1]},
    ):
        with pytest.raises(AssertionError):
            assert_etl_span(selection | mutation, source)
    source.published_at = "2023-08-19"
    with pytest.raises(AssertionError):
        assert_etl_span(selection, source)


def test_a_quote_may_run_into_the_next_stored_slice_only_with_the_text_stored_there():
    def stored(start, quote, sha="a" * 64):
        return SimpleNamespace(published_at=CUTOFF, original_sha256=sha, source_page=0, original_start=start, original_end=start + len(quote), quote=quote)

    first, second = stored(0, "계약 상대방은 농협은행이고 이자율은"), stored(20, "연 6.50%입니다. 끝")
    whole = "농협은행이고 이자율은 연 6.50%입니다."
    start = first.quote.index("농협")
    selection = {"source_sha256": "a" * 64, "source_span": [start, start + len(whole)], "quote": whole}
    assert first.original_end + 1 == second.original_start  # the space at the cut is not stored
    assert_etl_span(selection, first, [first, second])
    for stored_text, mutation in (
        ([first], {}), ([first, stored(20, "연 9.50%입니다. 끝")], {}), ([first, stored(20, second.quote, "b" * 64)], {}),
        ([first, stored(30, second.quote)], {}),  # text is missing between the two
        ([first, second], {"quote": whole.replace("6.50", "9.50")}), ([first, second], {"source_span": [20, 30], "quote": second.quote[:10]}),
    ):
        with pytest.raises(AssertionError):
            assert_etl_span(selection | mutation, first, stored_text)


def test_every_shown_quote_is_checked_against_its_place_in_the_stored_filing(candidate, originals):
    text = originals[COVER]
    source = SimpleNamespace(published_at=CUTOFF, original_sha256="a" * 64, source_page=1, original_start=40, original_end=40 + len(text), quote=text)

    def cited(quote):
        start = 40 + text.index(quote)
        return {"evidence_id": COVER, "quote": quote, "source_sha256": "a" * 64, "source_span": [start, start + len(quote)]}

    chosen, near = cited(f"{ISSUER} {ROLE}"), cited("보고자 : 주식회사 대양금속")
    candidate["coverage"]["openai"]["verified_evidence"] = [chosen]
    shown = candidate | {"selected": [chosen], "closest": [near]}
    assert_grounded(shown, originals, {COVER: source})
    for mutation in (
        {"selected": [chosen | {"source_span": [40, 45]}]}, {"selected": [chosen | {"quote": ROLE}]},
        {"closest": [near | {"quote": "보고자 : 주식회사 가나금속"}]}, {"closest": [near | {"evidence_id": "unknown"}]},
    ):
        with pytest.raises(AssertionError):
            assert_grounded(shown | mutation, originals, {COVER: source})


@pytest.mark.skipif(os.getenv("RISKGRAPH_GROUNDING_LIVE") != "1", reason="opt-in product API call")
def test_live_analyze_openai_to_qwen():
    originals = source_ranges()
    with httpx.Client(
        base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
        timeout=120, trust_env=False,
    ) as client:
        response = client.post("/analyze", json=CASE_REQUEST)
    assert response.status_code == 200
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    result = response.json()
    ports = LocalAnalysisPorts()
    evidence = {source.evidence_id: source for source in ports.evidence()}
    for key in ("namespace", "run_id"):
        assert result["coverage"]["etl"][key] == ports.etl()[key]
    assert_grounded(result, originals, evidence)
    assert any(
        item["evidence_id"] == COVER.removeprefix("YP-") and ROLE in item["quote"]
        for item in result["coverage"]["openai"]["verified_evidence"]
    ), "the official DART cover must be selected and establish the shareholder relationship"
