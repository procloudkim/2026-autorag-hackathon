from pathlib import Path

from streamlit.testing.v1 import AppTest


ENTRY = Path(__file__).resolve().parents[2] / "src/riskgraph/ui.py"


def test_case_selection_sets_its_own_question_and_date():
    ui = AppTest.from_file(str(ENTRY)).run()
    assert not ui.exception
    assert ui.date_input[0].value.isoformat() == "2019-07-10"
    ui.selectbox[0].select("태영건설").run()
    assert ui.date_input[0].value.isoformat() == "2023-06-30"
    assert "차입금" in ui.text_area[0].value


def test_offline_api_reports_an_error_and_preserves_the_question(monkeypatch):
    import httpx

    def offline(*args, **kwargs):
        raise httpx.ConnectError("private connection details")

    monkeypatch.setattr(httpx.Client, "post", offline)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.text_area[0].input("기준일에 알려진 위험은?")
    ui.button[0].click().run()
    assert ui.error and "API" in ui.error[0].value
    assert "private" not in ui.error[0].value
    assert ui.text_area[0].value == "기준일에 알려진 위험은?"


def test_insufficient_evidence_displays_abstention_and_the_submitted_question(monkeypatch):
    import httpx

    def abstain(client, url, *, json):
        assert url == "/analyze" and json["cutoff"] == "2019-07-10"
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost/analyze"), json={
            "company": json["company"], "cutoff": json["cutoff"], "cards": [], "coverage": {}, "warnings": ["원문 대조 필요"]
        })

    monkeypatch.setattr(httpx.Client, "post", abstain)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.text_area[0].input("기준일에 발생한 채무인가요?")
    ui.button[0].click().run()
    assert not ui.exception
    assert any("판단 유보" in item.value for item in ui.info)
    assert any("원문 대조 필요" in item.value for item in ui.warning)
    assert any("기준일에 발생한 채무인가요?" in item.value for item in ui.text)
    ui.selectbox[0].select("태영건설").run()
    assert not ui.warning


def test_source_link_is_restricted_to_public_web_schemes():
    from riskgraph.presentation import source_url

    assert source_url("https://kind.krx.co.kr/disclosure/123") == "https://kind.krx.co.kr/disclosure/123"
    assert source_url("javascript:alert(1)") is None
    assert source_url("https://user:password@example.org/doc") is None


def test_retrieved_card_shows_text_path_and_safe_original_link(monkeypatch):
    import httpx

    def found(client, url, *, json):
        card = {
            "title": "근거 카드 시험", "graph_path": {"entities": ["검증 대상", "계약 조건", "잠재적 의무"], "relations": ["HAS", "MAY_TRIGGER"], "evidence_ids": ["TEST-ID", "TEST-ID"]},
            "citations": [{"evidence_id": "TEST-ID", "source_url": "https://example.org/source", "location": "제2항"}],
        }
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost/analyze"), json={
            "company": json["company"], "cutoff": json["cutoff"], "cards": [card], "coverage": {"evidence": {"status": "ok", "eligible": 1}, "autorag": {"status": "ok", "methods": ["minsync-bm25"]}, "graph": {"status": "ok", "paths": [card["graph_path"]]}, "qwen": {"status": "unverified_missing_key"}}, "warnings": []
        })

    monkeypatch.setattr(httpx.Client, "post", found)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.button[0].click().run()
    assert not ui.exception
    assert any("검증 대상 → 계약 조건 → 잠재적 의무" in t.value for t in ui.text)
    assert any(m.label == "Qwen 생성" and "미호출" in m.value for m in ui.metric)
    assert ui.get("graphviz_chart")
    assert any(b.url == "https://example.org/source" for b in ui.get("link_button"))



def test_display_notes_need_all_returned_citations_and_a_publication_by_cutoff():
    from riskgraph.presentation import cited_items

    def note(event_day, refs):
        return {"event_date": event_day, "citations": [{"evidence_id": ref, "published_at": day} for ref, day in refs]}

    eligible = note("2019-03-19", [("original", "2019-03-19")])
    mixed = note("2019-03-19", [("original", "2019-03-19"), ("unreturned", "2019-03-19")])
    future = note("2019-03-19", [("original", "2019-03-20")])
    future_event = note("2019-03-20", [("original", "2019-03-19")])
    assert cited_items([eligible, mixed, future, future_event, note("2019-03-19", [])], "2019-03-19", {"original"}) == [eligible]


def test_download_uses_the_same_execution_and_omits_raw_text_and_private_fields():
    import json
    from riskgraph.presentation import public_receipt

    result = {
        "company": "신라젠", "cutoff": "2019-07-10", "question": "private question",
        "execution": {"id": "run-1", "started_at": "2026-12-10T06:00:00Z", "cpu_embedding": {"status": "not_used"}},
        "coverage": {
            "evidence": {"status": "ok", "eligible": 1},
            "autorag": {"status": "ok", "call": {"started_at": "2026-12-10T06:00:00Z", "elapsed_ms": 21},
                        "retrieved_sources": [{"evidence_id": "e1", "source_url": "https://example.org/doc", "quote": "private quote"}]},
            "graph": {"status": "ok", "paths": []},
            "qwen": {"status": "unverified_missing_key", "call": None, "header": "private credential"},
        }, "cards": [], "warnings": [],
    }
    data = public_receipt(result)
    assert data["execution"]["id"] == "run-1"
    assert data["coverage"]["autorag"]["call"]["elapsed_ms"] == 21
    assert data["coverage"]["qwen"]["call"] is None
    assert data["coverage"]["autorag"]["retrieved_sources"][0]["evidence_id"] == "e1"
    assert "private" not in json.dumps(data)
