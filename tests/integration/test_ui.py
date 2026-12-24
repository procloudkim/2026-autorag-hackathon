from pathlib import Path

from streamlit.testing.v1 import AppTest


READY_ETL = {"status": "ready", "namespace": "audit", "run_id": "snapshot-123", "document_count": 3, "capture_count": 5}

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
            "company": json["company"], "cutoff": json["cutoff"], "cards": [], "coverage": {"etl": READY_ETL}, "warnings": ["원문 대조 필요"]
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
            "citations": [{"evidence_id": "TEST-ID", "source_url": "https://example.org/source", "location": "제2항", "published_at": "2019-03-19", "source_sha256": "b" * 64, "source_span": [3, 5], "document_id": "doc"}],
        }
        names = card["graph_path"]["entities"]
        edges = [{**card["citations"][0], "from": names[i], "to": names[i + 1], "kind": kind}
                 for i, kind in enumerate(card["graph_path"]["relations"])]
        card["graph_path"].update(namespace="audit", run_id="snapshot-123", lineage=edges)
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost/analyze"), json={
            "company": json["company"], "cutoff": json["cutoff"], "cards": [card], "coverage": {"etl": READY_ETL, "evidence": {"status": "ok", "eligible": 1}, "autorag": {"status": "ok", "methods": ["minsync-bm25"]}, "graph": {"status": "ok", "paths": [card["graph_path"]]}, "qwen": {"status": "unverified_missing_key"}}, "warnings": [],
            "selected": [{**card["citations"][0], "evidence_id": "SEARCH-ONLY", "quote": "경로에 없는 근거에서 고른 문장입니다.",
                          "names_above": ["요약 별도재무정보 (단위 : 천원)", "제 51 기"]}],
            "filing_words": ["채무보증금액"],
        })

    monkeypatch.setattr(httpx.Client, "post", found)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.button[0].click().run()
    assert not ui.exception
    assert any("검증 대상 → 계약 조건 → 잠재적 의무" in t.value for t in ui.text)
    chosen = "경로에 없는 근거에서 고른 문장입니다."  # in no card, so it is shown on its own, without a click
    assert any(t.value == chosen for t in ui.text) and not any(t.value == chosen for box in ui.expander for t in box.text)
    assert any("요약 별도재무정보 (단위 : 천원), 제 51 기" in item.value for item in ui.caption)  # the quote does not say which statement it is from
    assert any("함께 찾은 이름: 채무보증금액" in item.value for item in ui.caption)
    assert any(m.label == "Qwen 생성" and "미호출" in m.value for m in ui.metric)
    assert any("snapshot-123" in item.value for item in ui.caption)
    assert any("b" * 64 in item.value for item in ui.caption)
    assert ui.get("graphviz_chart")
    assert any(b.url == "https://example.org/source" for b in ui.get("link_button"))



def test_download_uses_the_same_execution_and_omits_raw_text_and_private_fields():
    import json
    from riskgraph.presentation import public_receipt

    result = {
        "company": "신라젠", "cutoff": "2019-07-10", "question": "private question",
        "execution": {"id": "run-1", "started_at": "2026-12-10T06:00:00Z", "cpu_embedding": {"status": "not_used"}},
        "coverage": {
            "etl": READY_ETL, "evidence": {"status": "ok", "eligible": 1},
            "autorag": {"status": "ok", "call": {"started_at": "2026-12-10T06:00:00Z", "elapsed_ms": 21},
                        "retrieved_sources": [{"evidence_id": "e1", "source_url": "https://example.org/doc", "quote": "private quote"}]},
            "graph": {"status": "ok", "paths": []},
            "openai": {"status": "verified", "verified_evidence": [{"evidence_id": "e1", "segment_id": "span-1", "source_span": [6, 8], "quote": "원문", "internal": "private trace"}],
                       "call": {"purpose": "public_disclosure_evidence_extraction", "http_status": 200, "headers": "private headers"}},
            "qwen": {"status": "unverified_missing_key", "call": None, "header": "private credential"},
        }, "cards": [], "warnings": [],
    }
    data = public_receipt(result)
    assert data["execution"]["id"] == "run-1"
    assert data["coverage"]["etl"] == READY_ETL
    assert data["coverage"]["openai"]["verified_evidence"] == [{"evidence_id": "e1", "segment_id": "span-1", "source_span": [6, 8], "quote": "원문"}]
    assert data["coverage"]["openai"]["call"]["http_status"] == 200
    assert data["coverage"]["autorag"]["call"]["elapsed_ms"] == 21
    assert data["coverage"]["qwen"]["call"] is None
    assert data["coverage"]["autorag"]["retrieved_sources"][0]["evidence_id"] == "e1"
    assert "private" not in json.dumps(data)


def test_serving_ui_withholds_legacy_graph_without_an_etl_run(monkeypatch):
    import httpx

    def curated(client, url, *, json):
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost/analyze"), json={
            **json, "cards": [{"title": "legacy-card"}], "coverage": {"graph": {"status": "ok"}}, "warnings": [],
        })

    monkeypatch.setattr(httpx.Client, "post", curated)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.button[0].click().run()
    assert not ui.exception
    assert not any(item.value == "legacy-card" for item in ui.subheader)
    assert not ui.get("graphviz_chart") and not ui.get("download_button")
    assert any("ETL" in item.value for item in ui.warning)


def test_result_rejects_cross_snapshot_edges_and_untraceable_citations():
    from riskgraph.presentation import traceable_card

    source = {"evidence_id": "span", "document_id": "doc", "source_sha256": "b" * 64,
              "source_url": "https://example.org/report", "source_span": [5, 7],
              "published_at": "2023-06-30", "location": "PDF 2쪽", "quote": "근거"}
    edge = {key: value for key, value in source.items() if key != "quote"}
    path = {"namespace": "audit", "run_id": "snapshot-123", "entities": ["기업", "보증", "조건"],
            "relations": ["PROVIDES", "REQUIRES"], "evidence_ids": ["span", "span"],
            "lineage": [dict(edge, **{"from": "기업", "to": "보증", "kind": "PROVIDES"}),
                        dict(edge, **{"from": "보증", "to": "조건", "kind": "REQUIRES"})]}
    card = {"graph_path": path, "citations": [source]}
    assert traceable_card(card, READY_ETL, "2023-06-30")
    assert not traceable_card(card, READY_ETL, "2023-06-29")
    assert not traceable_card({**card, "graph_path": {**path, "run_id": "older"}}, READY_ETL, "2023-06-30")
    assert not traceable_card({**card, "citations": [{**source, "source_sha256": "a" * 64}]}, READY_ETL, "2023-06-30")

    mismatched_edge = {**path, "lineage": [dict(path["lineage"][0], kind="OTHER"), path["lineage"][1]]}
    assert not traceable_card({**card, "graph_path": mismatched_edge}, READY_ETL, "2023-06-30")
    future = {**source, "published_at": "2023-07-01"}
    assert not traceable_card({**card, "citations": [future, source]}, READY_ETL, "2023-06-30")


def test_timeline_opens_the_dated_source_and_links_its_graph():
    sources = [
        {"document_id": "b", "title": "대여 결정", "published_at": "2023-08-10", "source_url": "https://dart.fss.or.kr/b"},
        {"document_id": "a", "title": "담보 신고", "published_at": "2023-08-01", "source_url": "https://dart.fss.or.kr/a"},
    ]
    cards = [{"citations": sources}, {"citations": [sources[0]]}]
    ui = AppTest.from_string(
        "from riskgraph.presentation import render_timeline\n"
        f"render_timeline({cards!r}, '2023-08-31')"
    ).run()
    assert not ui.exception
    assert len(ui.get("vega_lite_chart")) == 1
    assert [b.url for b in ui.get("link_button")] == [s["source_url"] for s in reversed(sources)]
    assert any("#riskgraph-card-1" in m.value for m in ui.markdown)


def test_followup_reuses_the_selected_company_cutoff_and_previous_question(monkeypatch):
    import httpx

    calls = []
    def answer(client, url, *, json):
        calls.append(json)
        return httpx.Response(200, request=httpx.Request("POST", "http://localhost/analyze"),
                              json={**json, "cards": [], "coverage": {"etl": READY_ETL}, "warnings": []})
    monkeypatch.setattr(httpx.Client, "post", answer)
    ui = AppTest.from_file(str(ENTRY)).run()
    ui.text_area[0].input("어떤 담보인가요?")
    ui.button[0].click().run()
    ui.text_input[0].input("그 계약에 붙은 조건은?")
    next(b for b in ui.button if b.label == "후속 질문 분석").click().run()
    assert not ui.exception
    assert len(calls) == 2 and calls[1]["company"] == "신라젠" and calls[1]["cutoff"] == "2019-07-10"
    assert "그 계약에 붙은 조건은?" in calls[1]["question"] and "어떤 담보인가요?" in calls[1]["question"]
    ui.selectbox[0].select("태영건설").run()
    assert not any(b.label == "후속 질문 분석" for b in ui.button)


def test_company_picker_searches_all_indexed_issuers_by_historic_name_and_identifier():
    ui = AppTest.from_file(str(ENTRY)).run()
    options = ui.selectbox[0].options
    assert any("대양금속" in v and "00111111" in v for v in options)
    assert not any("블루산업개발" in v for v in options)
    ui.selectbox[0].select("대양금속").run()
    assert ui.date_input[0].value.isoformat() == "2023-08-31"


def test_model_calls_show_the_verified_passage_and_link_from_the_same_request():
    source = {
        "evidence_id": "EXAMPLE", "document_id": "report", "segment_id": "EXAMPLE:0:5",
        "published_at": "2019-03-21", "location": "발행결과 표", "source_span": [20, 25],
        "source_url": "https://dart.fss.or.kr/report/viewer.do?rcpNo=20190321901014", "quote": "납입 완료",
    }
    def provider_call(model):
        return {"response_model": model, "requested_model": model, "http_status": 200,
                "started_at": "2026-12-10T06:00:00Z", "elapsed_ms": 300}
    result = {"company": "사례", "cutoff": "2019-03-21", "execution": {"id": "test-only", "started_at": "today"},
              "coverage": {"openai": {"status": "verified", "call": provider_call("selection-model"),
                                      "verified_evidence": [source]},
                           "qwen": {"status": "verified", "call": provider_call("answer-model"),
                                    "verified_excerpt": {"evidence_id": "EXAMPLE", "quote": "납입 완료"}}}}
    def screen():
        return AppTest.from_string("from riskgraph.presentation import render_execution\n"
                                   f"render_execution({result!r})").run()
    ui = screen()
    assert not ui.exception
    assert len([item for item in ui.text if item.value == "납입 완료"]) == 2
    assert any("selection-model" in item.value for item in ui.text)
    assert any("answer-model" in item.value for item in ui.text)
    assert [b.url for b in ui.get("link_button")] == [source["source_url"]] * 2
    result["coverage"]["qwen"]["verified_excerpt"]["quote"] = "다른 공시"
    assert not any(t.value == "다른 공시" for t in screen().text)
    result["coverage"]["openai"]["status"] = "unverified_output"
    assert not screen().get("link_button")
