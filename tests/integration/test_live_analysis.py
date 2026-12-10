"""Exercise the running local API, its real data sources and cutoff filtering."""

import json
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
        ("신라젠", "2019-07-10", "임상 무용성 평가가 전환사채의 수익률과 상환 부담에 어떻게 연결되는가?", "SL-KIND-20190319002301"),
        ("태영건설", "2023-06-30", "PF 보증 부담과 이를 완화하는 근거는 무엇인가?", "TY-KIS-rs20230616-39"),
        ("영풍제지", "2023-08-31", "대양금속의 주식담보계약은 지분에 어떤 조건부 영향을 줄 수 있는가?", "YP-DART-20230818000424"),
    ],
)
def test_case_returns_original_evidence(company, cutoff, question, document_id):
    with httpx.Client(base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
                      timeout=120, trust_env=False) as client:
        response = client.post("/analyze", json={"company": company, "cutoff": cutoff, "question": question})
    assert response.status_code == 200
    result = response.json()
    assert result["cutoff"] == cutoff and result["cards"]
    assert document_id in json.dumps(result["cards"], ensure_ascii=False)
    assert result["coverage"]


def test_day_before_first_disclosure_excludes_its_evidence():
    with httpx.Client(base_url=os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000"),
                      timeout=120, trust_env=False) as client:
        response = client.post("/analyze", json={
            "company": "신라젠", "cutoff": "2019-03-18", "question": "제30회 전환사채의 조건은?"
        })
    assert response.status_code == 200
    result = response.json()
    assert result["cutoff"] == "2019-03-18"
    assert "SL-KIND-20190319002301" not in json.dumps(result["cards"], ensure_ascii=False)
