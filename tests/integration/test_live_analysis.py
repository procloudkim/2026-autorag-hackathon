"""Exercise the running local API, its real data sources and cutoff filtering."""

import os

import httpx
import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("RISKGRAPH_LIVE_E2E") != "1",
    reason="requires the running local RiskGraph API, source corpus and graph",
)


@pytest.mark.parametrize(
    ("company", "cutoff", "question", "document_id"),
    [
        ("신라젠", "2019-07-10", "임상 무용성 평가가 전환사채의 수익률과 상환 부담에 어떻게 연결되는가?", "KIND-20190319002301"),
        ("태영건설", "2023-06-30", "PF 보증 부담과 이를 완화하는 근거는 무엇인가?", "KIS-rs20230616-39"),
        ("영풍제지", "2023-08-31", "대양금속의 주식담보계약은 지분에 어떤 조건부 영향을 줄 수 있는가?", "DART-20230818000424"),
    ],
)
def test_case_returns_original_evidence(company, cutoff, question, document_id):
    with httpx.Client(base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
                      timeout=120, trust_env=False) as client:
        response = client.post("/analyze", json={"company": company, "cutoff": cutoff, "question": question})
    assert response.status_code == 200
    result = response.json()
    assert result["cutoff"] == cutoff and result["cards"]
    etl = result["coverage"]["etl"]
    assert etl["status"] == "ready"
    risk_cards = [card for card in result["cards"] if card["path_kind"] == "risk"]
    assert any(document_id == ref["document_id"] for card in risk_cards for ref in card["citations"])
    for card in result["cards"]:
        path = card["graph_path"]
        assert path["run_id"] == etl["run_id"] and path["namespace"] == etl["namespace"]
        assert len(path["lineage"]) == 2
        for edge in path["lineage"]:
            assert len(edge["source_sha256"]) == 64 and edge["location"]
            assert edge["published_at"] <= cutoff



def test_day_before_first_disclosure_excludes_its_evidence():
    with httpx.Client(base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
                      timeout=120, trust_env=False) as client:
        response = client.post("/analyze", json={
            "company": "신라젠", "cutoff": "2019-03-18", "question": "제30회 전환사채의 조건은?"
        })
    assert response.status_code == 200
    result = response.json()
    assert result["cutoff"] == "2019-03-18"
    assert result["coverage"]["etl"]["status"] == "ready"
    assert result["cards"] == []
