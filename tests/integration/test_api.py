from fastapi.testclient import TestClient

from riskgraph.api import create_app


def test_analysis_forwards_the_original_question_and_iso_cutoff():
    calls = []

    def analyze(company, cutoff, question):
        calls.append((company, cutoff, question))
        return {"company": company, "cutoff": cutoff, "cards": [], "coverage": {}, "warnings": ["test"]}

    client = TestClient(create_app(analyze))
    body = {"company": "신라젠", "cutoff": "2019-07-10", "question": "부정적 평가 시 재무 부담은?"}
    response = client.post("/analyze", json=body)
    assert response.status_code == 200
    assert calls == [("신라젠", "2019-07-10", "부정적 평가 시 재무 부담은?")]
    assert response.json()["warnings"] == ["test"]


def test_invalid_input_is_rejected_before_retrieval():
    client = TestClient(create_app(lambda *_: {}))
    form = {"company": "신라젠", "cutoff": "2019-07-10", "question": "상환 조건은?"}
    for invalid in ({"cutoff": "2019-02-30"}, {"cutoff": "20190710"}, {"question": "  "}, {"company": ""}):
        assert client.post("/analyze", json=form | invalid).status_code == 422


def test_unavailable_adapter_returns_no_fabricated_cards_or_error_details():
    def unavailable(*_):
        raise RuntimeError("private adapter diagnostic")

    client = TestClient(create_app(unavailable), raise_server_exceptions=False)
    response = client.post("/analyze", json={"company": "신라젠", "cutoff": "2019-07-10", "question": "계약 조건은?"})
    assert response.status_code == 503
    assert "cards" not in response.json() and "private" not in response.text


def test_ready_reports_the_readable_etl_snapshot_and_withholds_internal_errors():
    snapshot = {"status": "ready", "namespace": "audit", "run_id": "abc", "document_count": 3, "capture_count": 5}
    client = TestClient(create_app(readiness=lambda: snapshot))
    assert client.get("/ready").json() == snapshot
    def unavailable():
        raise ValueError("private path")
    response = TestClient(create_app(readiness=unavailable)).get("/ready")
    assert response.status_code == 503 and "private" not in response.text
