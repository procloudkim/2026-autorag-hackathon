from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from riskgraph.application.analysis import AnalysisUnavailable, ETLNotReady, Evidence
from riskgraph.application.workspace import Workspace
from riskgraph.workspace_api import UNAVAILABLE, create_workspace_app


QUOTE = "원문 발췌 문장입니다."


class Ports:
    def etl(self):
        return {"status": "ready", "namespace": "fixture", "run_id": "run-1", "document_count": 2, "capture_count": 3}

    def evidence(self):
        return [
            Evidence("a1", "dA1", "주요사항보고서(전환사채권발행결정)", "2023-01-10", "https://example.org/dA1", "p. 1",
                     QUOTE, {"c": "가나"}, "risk", "a" * 64, 0, len(QUOTE), (("가나", "ISSUED", "제1회 전환사채"),), 1),
            Evidence("a2", "dA2", "타인에대한채무보증결정", "2023-01-11", "https://example.org/dA2", "p. 1",
                     QUOTE, {"c": "가나"}, "risk", "a" * 64, 0, len(QUOTE), (("가나", "GUARANTEED", "보증 대상"),), 1),
        ]

    def issuers(self):
        return {"가나": ("00000001", "2023-01-10")}


class BrokenPorts(Ports):
    def evidence(self):
        raise ETLNotReady("private warehouse path /secret/location")


def client(ports=Ports, analyzer=lambda *_: {}, **options):
    app = create_workspace_app(workspace_factory=lambda: Workspace(ports()), analyzer=analyzer,
                               readiness=lambda: {"status": "ready"}, **options)
    return TestClient(app, raise_server_exceptions=False)


def test_read_routes_return_point_in_time_contract_shapes():
    api = client()
    assert [entry["name"] for entry in api.get("/api/v1/companies").json()["companies"]] == ["가나"]
    on_day = api.get("/api/v1/workspace", params={"company": " 가나 ", "as_of": "2023-01-10"}).json()
    assert on_day["company"] == "가나" and [doc["document_id"] for doc in on_day["documents"]] == ["dA1"]
    next_day = api.get("/api/v1/workspace", params={"company": "가나", "as_of": "2023-01-11"}).json()
    assert [doc["document_id"] for doc in next_day["documents"]] == ["dA1", "dA2"]
    screen = api.get("/api/v1/screener", params={"as_of": "2023-01-10", "conditions": "cb_issuance, debt_guarantee"}).json()
    assert screen["selected"] == ["cb_issuance", "debt_guarantee"] and screen["rows"][0]["matched_count"] == 1
    assert api.get("/api/v1/screener", params={"as_of": "2023-01-11", "conditions": ""}).json()["rows"][0]["matched_count"] == 2
    cases = api.get("/api/v1/cases").json()
    assert [case["case_id"] for case in cases["cases"]] == ["RG-CASE-01", "RG-CASE-02", "RG-CASE-03"]
    assert all(case["document_count"] == 0 and case["patterns"] == [] for case in cases["cases"])


def test_invalid_queries_are_rejected_with_422():
    api = client()
    for params in ({"company": "가나", "as_of": "2023-02-30"}, {"company": "가나", "as_of": "20230110"},
                   {"company": "   ", "as_of": "2023-01-10"}, {"company": "가" * 101, "as_of": "2023-01-10"},
                   {"as_of": "2023-01-10"}, {"company": "가나"}):
        assert api.get("/api/v1/workspace", params=params).status_code == 422, params
    for params in ({"as_of": "2023-13-01"}, {"as_of": "2023-01-10", "conditions": "made_up"},
                   {"as_of": "2023-01-10", "min_matches": "-1"}, {"as_of": "2023-01-10", "min_matches": "21"},
                   {"as_of": "2023-01-10", "min_matches": "many"}, {}):
        assert api.get("/api/v1/screener", params=params).status_code == 422, params
    assert api.get("/api/v1/screener", params={"as_of": "2023-01-10", "min_matches": "0"}).status_code == 200
    body = {"company": "가나", "as_of": "2023-01-10", "question": "조건은?"}
    for invalid in ({"as_of": "2023-02-30"}, {"question": "  "}, {"company": ""}, {"question": "가" * 2001}, {"extra": 1}):
        assert api.post("/api/v1/ask", json=body | invalid).status_code == 422, invalid


def test_internal_failures_become_503_without_internal_details():
    def broken_factory():
        raise RuntimeError("private factory diagnostic")

    def broken_analyzer(*_):
        raise RuntimeError("private adapter diagnostic")

    failing_factory = TestClient(create_workspace_app(workspace_factory=broken_factory, readiness=lambda: {}),
                                 raise_server_exceptions=False)
    body = {"company": "가나", "as_of": "2023-01-10", "question": "조건은?"}
    responses = [failing_factory.get("/api/v1/companies"), failing_factory.get("/api/v1/cases"),
                 failing_factory.get("/api/v1/boundaries"), client(BrokenPorts).get("/api/v1/boundaries"),
                 client(BrokenPorts).get("/api/v1/companies"), client(BrokenPorts).get("/api/v1/cases"),
                 client(BrokenPorts).get("/api/v1/workspace", params={"company": "가나", "as_of": "2023-01-10"}),
                 client(BrokenPorts).get("/api/v1/screener", params={"as_of": "2023-01-10"}),
                 client(analyzer=broken_analyzer).post("/api/v1/ask", json=body),
                 client(analyzer=lambda *_: {"cards": []}).post("/api/v1/ask", json=body)]
    for response in responses:
        assert response.status_code == 503
        assert set(response.json()) == {"detail"} and response.json()["detail"]
        assert "private" not in response.text and "secret" not in response.text and "Traceback" not in response.text


SOURCE = {"evidence_id": "e1", "document_id": "d1", "title": "공식 보고서", "published_at": "2023-01-01", "location": "p. 2",
          "source_url": "https://example.org/report", "source_sha256": "b" * 64, "source_span": [3, 9], "quote": "원문"}
LINKED = {key: SOURCE[key] for key in ("evidence_id", "document_id", "published_at", "location", "source_url",
                                       "source_sha256", "source_span")}


def analysis_result(run_id="run-1", etl_status="ready"):
    path = {"entities": ["가나", "계약", "조건"], "relations": ["HAS", "REQUIRES"], "evidence_ids": ["e1", "e1"],
            "lineage": [{"from": "가나", "kind": "HAS", "to": "계약", **LINKED},
                        {"from": "계약", "kind": "REQUIRES", "to": "조건", **LINKED}],
            "namespace": "fixture", "run_id": run_id, "path_kind": "risk"}
    card = {"title": "가나 → 계약 → 조건", "path_kind": "risk", "summary": "요약", "graph_path": path,
            "citations": [SOURCE], "mitigations": [], "uncertainty": "유보"}
    return {"company": "가나", "cutoff": "2023-01-10", "cards": [card], "warnings": ["알림"],
            "execution": {"id": "exec-1", "started_at": "2026-01-01T00:00:00.000Z",
                          "cpu_embedding": {"status": "not_used", "scope": "analysis_request"}},
            "coverage": {"etl": {"status": etl_status, "namespace": "fixture", "run_id": "run-1",
                                 "document_count": 2, "capture_count": 3},
                         "evidence": {"status": "ok", "eligible": 5, "available": 5, "candidate_document_count": 2,
                                      "candidate_document_ids": ["d1", "d2"]},
                         "autorag": {"status": "ok", "methods": ["minsync-bm25"], "call": None, "retrieved_sources": []},
                         "graph": {"status": "ok", "paths": [path]},
                         "openai": {"status": "verified", "call": None, "verified_evidence": []},
                         "qwen": {"status": "verified", "call": None}}}


def ask(result):
    calls = []

    def analyzer(company, cutoff, question):
        calls.append((company, cutoff, question))
        return result

    response = client(analyzer=analyzer).post(
        "/api/v1/ask", json={"company": " 가나 ", "as_of": "2023-01-10", "question": " 계약의 조건은? "})
    assert response.status_code == 200 and calls == [("가나", "2023-01-10", "계약의 조건은?")]
    return response.json()


def test_ask_returns_traceable_cards_with_summary_and_receipt():
    answer = ask(analysis_result())
    assert answer["display"] == "cards" and answer["withheld_reason"] is None
    assert [card["title"] for card in answer["cards"]] == ["가나 → 계약 → 조건"]
    assert answer["summary"] == {"eligible": 5, "candidate_document_count": 2, "graph_status": "ok", "graph_path_count": 1,
                                 "autorag_status": "ok", "autorag_methods": ["minsync-bm25"],
                                 "openai_status": "verified", "qwen_status": "verified"}
    assert answer["receipt"]["execution"]["id"] == "exec-1" and answer["warnings"] == ["알림"]
    assert (answer["company"], answer["as_of"], answer["question"]) == ("가나", "2023-01-10", "계약의 조건은?")
    assert set(answer) == {"company", "as_of", "question", "display", "withheld_reason", "pledged_total", "filing_words", "selected", "closest", "cards", "warnings",
                           "summary", "receipt"}


def test_the_names_added_to_the_search_are_passed_on_to_the_screen_and_not_to_the_receipt():
    answer = ask(analysis_result() | {"filing_words": ["채무보증금액"]})
    assert answer["filing_words"] == ["채무보증금액"] and "채무보증금액" not in str(answer["receipt"])
    assert ask(analysis_result())["filing_words"] == []


def test_a_stored_total_is_passed_on_unless_the_answer_is_withheld():
    total = {"status": "answered", "value": "1,000"}
    assert ask(analysis_result() | {"pledged_total": total})["pledged_total"] == total
    assert ask(analysis_result())["pledged_total"] is None
    for result in (analysis_result(run_id="another-run"), analysis_result(etl_status="not_ready")):
        assert ask(result | {"pledged_total": total})["pledged_total"] is None


@pytest.mark.parametrize("field", ["selected", "closest"])
def test_quotes_are_passed_on_unless_the_answer_is_withheld(field):
    quotes = [SOURCE | {"later_days": []}]
    assert ask(analysis_result() | {field: quotes})[field] == quotes
    assert ask(analysis_result())[field] == []
    for result in (analysis_result(run_id="another-run"), analysis_result(etl_status="not_ready")):
        assert ask(result | {field: quotes})[field] == []


def test_ask_withholds_every_card_when_one_is_not_traceable():
    answer = ask(analysis_result(run_id="another-run"))
    assert answer["display"] == "withheld" and answer["cards"] == [] and answer["withheld_reason"]


def test_ask_withholds_cards_when_etl_coverage_is_not_ready():
    answer = ask(analysis_result(etl_status="not_ready"))
    assert answer["display"] == "withheld" and answer["cards"] == [] and answer["withheld_reason"]


def quoted_result(**options):
    result = analysis_result(**options)
    result["coverage"]["openai"] = {"status": "verified", "call": {"elapsed_ms": 12, "http_status": 200},
                                    "verified_evidence": [{"evidence_id": "e1", "document_id": "d1", "quote": "모델이 고른 원문"}]}
    result["coverage"]["qwen"] = {"status": "verified", "call": {"elapsed_ms": 7, "http_status": 200},
                                  "verified_excerpt": {"evidence_id": "e1", "quote": "모델이 고른 원문"}}
    return result


def test_withheld_answer_carries_no_verbatim_quotes_in_the_receipt():
    for result in (quoted_result(run_id="another-run"), quoted_result(etl_status="not_ready")):
        answer = ask(result)
        coverage = answer["receipt"]["coverage"]
        assert answer["display"] == "withheld" and "모델이 고른 원문" not in str(answer)
        assert coverage["openai"]["verified_evidence"] == [] and coverage["qwen"]["verified_excerpt"] is None
        assert coverage["openai"]["status"] == "verified" and coverage["openai"]["call"] == {"elapsed_ms": 12, "http_status": 200}
        assert coverage["qwen"]["status"] == "verified" and coverage["qwen"]["call"] == {"elapsed_ms": 7, "http_status": 200}


def test_shown_answer_keeps_the_verified_quotes_in_the_receipt():
    coverage = ask(quoted_result())["receipt"]["coverage"]
    assert coverage["openai"]["verified_evidence"][0]["quote"] == "모델이 고른 원문"
    assert coverage["qwen"]["verified_excerpt"] == {"evidence_id": "e1", "quote": "모델이 고른 원문"}


def test_ask_rejects_an_impossible_day_without_parser_text():
    response = client().post("/api/v1/ask", json={"company": "가나", "as_of": "2023-02-30", "question": "조건은?"})
    assert response.status_code == 422 and "range" not in response.text and "month" not in response.text


def test_existing_routes_remain_and_static_mount_depends_on_built_frontend(tmp_path):
    without = create_workspace_app(workspace_factory=lambda: Workspace(Ports()), readiness=lambda: {"status": "ready"},
                                   dist=tmp_path / "missing")
    paths = {route.path for route in without.routes}
    assert {"/ready", "/analyze", "/api/v1/companies", "/api/v1/workspace", "/api/v1/screener", "/api/v1/cases",
            "/api/v1/ask", "/api/v1/boundaries"} <= paths
    assert all(getattr(route, "name", "") != "workspace-frontend" for route in without.routes)
    api = TestClient(without)
    assert api.get("/").status_code == 404 and api.get("/ready").json() == {"status": "ready"}
    assert api.get("/api/v1/companies").status_code == 200

    (tmp_path / "index.html").write_text("<!doctype html><title>RiskGraph</title>", encoding="utf-8")
    served = TestClient(create_workspace_app(workspace_factory=lambda: Workspace(Ports()),
                                             readiness=lambda: {"status": "ready"}, dist=tmp_path))
    assert "RiskGraph" in served.get("/").text
    assert served.get("/api/v1/companies").json()["companies"][0]["name"] == "가나"
    assert served.get("/ready").json() == {"status": "ready"}


class MarketPorts(Ports):
    def disclosure_index(self):
        return {
            "source": "시험 목록", "period_start": "2023-01-01", "period_end": "2023-01-31", "markets": {"K": "코스닥"},
            "disclosure_types": {"B": "주요사항보고"}, "fetched_at": "2026-12-10T08:00:00+00:00",
            "queries": [{"complete": True}], "row_count": 2,
            "rows": [["00000009", "사아", "000009", "K", "금전대여결정", "20230110000001", "2023-01-10"],
                     ["00000009", "사아", "000009", "K", "타인에대한채무보증결정", "20230111000002", "2023-01-11"]],
        }


def test_screener_market_scope_applies_the_same_day_rule_over_http():
    api = client(MarketPorts)
    on_day = api.get("/api/v1/screener", params={"as_of": "2023-01-10", "scope": "market"}).json()
    assert on_day["scope"] == "market" and [(row["company"], row["matched_count"]) for row in on_day["rows"]] == [("사아", 1)]
    next_day = api.get("/api/v1/screener", params={"as_of": "2023-01-11", "scope": "market"}).json()
    assert next_day["rows"][0]["matched_count"] == 2 and next_day["rows"][0]["workspace"] is False


def test_screener_rejects_an_unknown_scope_and_an_out_of_range_limit():
    api = client(MarketPorts)
    assert api.get("/api/v1/screener", params={"as_of": "2023-01-10", "scope": "everything"}).status_code == 422
    assert api.get("/api/v1/screener", params={"as_of": "2023-01-10", "limit": "0"}).status_code == 422
    assert api.get("/api/v1/screener", params={"as_of": "2023-01-10", "limit": "501"}).status_code == 422


def test_market_scope_without_a_collected_index_is_a_generic_503():
    response = client().get("/api/v1/screener", params={"as_of": "2023-01-10", "scope": "market"})
    assert response.status_code == 503 and "disclosure_index" not in response.text


def test_boundaries_route_lists_the_verified_and_market_days():
    response = client(MarketPorts).get("/api/v1/boundaries")
    assert response.status_code == 200
    assert response.json() == {"verified": ["2023-01-10", "2023-01-11"],
                               "market": ["2023-01-01", "2023-01-10", "2023-01-11", "2023-02-01"]}
    assert client().get("/api/v1/boundaries").json() == {"verified": ["2023-01-10", "2023-01-11"], "market": []}


def test_boundaries_route_answers_the_generic_503_when_a_port_raises():
    class BrokenIndexPorts(MarketPorts):
        def disclosure_index(self):
            raise ETLNotReady("private index path /secret/location")

    for ports in (BrokenPorts, BrokenIndexPorts):
        response = client(ports).get("/api/v1/boundaries")
        assert response.status_code == 503 and response.json() == {"detail": UNAVAILABLE}
        assert "private" not in response.text and "secret" not in response.text


def test_boundaries_route_only_answers_get():
    assert client().post("/api/v1/boundaries").status_code == 405


class StoredFacts:
    """Two filings of one company as the fact store returns them."""

    def fact_companies(self):
        return [{"company": "가나", "names": ["가나", "옛이름"], "documents": 2, "first_day": "2023-08-10", "last_day": "2023-08-20"}]

    def catalog(self, company, day):
        return [{"base_form": "금전대여결정", "item_path": "이율(%)", "row_key": None, "column_name": None, "has_number": True, "has_day": False}]

    def standing_facts(self, day, item, **_):
        return [{"document_id": name, "company": "옛이름", "table_no": 0, "row_no": 1, "item_path": item, "row_key": None, "column_name": None, "value_text": text,
                 "base_form": "금전대여결정", "form": "금전대여결정", "reporter": None, "published_at": on, "current_cells": [],
                 "source_url": f"https://example.org/{name}"}
                for name, on, text in (("B", "2023-08-20", "5.5"), ("A", "2023-08-10", "4.6")) if on <= day]

    def near(self, question, names):
        return [1.0] * len(names)


def test_a_number_is_looked_up_in_the_stored_facts_as_of_the_day():
    api = client(facts=StoredFacts)
    assert api.get("/api/v1/facts/companies").json() == {
        "status": "ready", "companies": [
            {"name": "가나", "names": ["가나", "옛이름"], "documents": 2, "first_day": "2023-08-10", "last_day": "2023-08-20"}]}
    asked = {"company": "가나", "as_of": "2023-08-19", "question": "이율은 몇 %인가요?"}
    found = api.post("/api/v1/facts", json=asked).json()
    assert {key: found[key] for key in asked} == asked and found["status"] == "ready" and found["pledged_total"] is None
    assert found["by_meaning"]
    assert [(item["item"], [value["value"] for value in item["values"]]) for item in found["items"]] == [("이율(%)", ["4.6"])]
    assert api.post("/api/v1/facts", json=asked | {"as_of": "2023-02-30"}).status_code == 422


def test_opening_the_number_screen_reads_the_model_before_the_first_question():
    asked = []

    class Warm(StoredFacts):
        def near(self, question, names):
            asked.append((question, names))
            return []

    class NotConnected(Warm):
        def fact_companies(self):
            raise AnalysisUnavailable

    assert client(facts=Warm).get("/api/v1/facts/companies").json()["status"] == "ready"
    assert client(facts=NotConnected).get("/api/v1/facts/companies").json()["status"] == "not_connected"
    assert asked == [("", [])]


def test_the_number_screen_learns_from_the_filings_who_the_largest_shareholder_is(monkeypatch):
    passed = []

    def lookup(*_, largest_holder):
        passed.append(largest_holder)
        return {"pledged_total": None, "items": [], "by_meaning": False}

    class Told(StoredFacts):
        def evidence(self):
            return [replace(Ports().evidence()[0], published_at=day, relations=(
                ("가나", "HAS_MAJOR_SHAREHOLDER", holder), ("다라", "HAS_MAJOR_SHAREHOLDER", "마법인")))
                for day, holder in (("2023-08-19", "나법인"), ("2023-08-20", "바법인"))]

    class NoSnapshot(StoredFacts):
        def evidence(self):
            raise ETLNotReady

    monkeypatch.setattr("riskgraph.application.fact_lookup.lookup", lookup)
    asked = {"company": "가나", "as_of": "2023-08-19", "question": "최대주주가 담보로 맡긴 주식은 모두 몇 주인가요?"}
    for facts, question in ((Told, asked["question"]), (NoSnapshot, asked["question"]), (StoredFacts, "이율은 몇 %인가요?")):
        assert client(facts=facts).post("/api/v1/facts", json=asked | {"question": question}).json()["status"] == "ready"
    assert passed == ["나법인", None, None]  # without the word the filings are not even read


def test_a_missing_fact_store_is_told_apart_from_an_empty_answer():
    class NotConnected(StoredFacts):
        def fact_companies(self):
            raise AnalysisUnavailable

        def catalog(self, **_):
            raise AnalysisUnavailable

    api = client(facts=NotConnected)
    assert api.get("/api/v1/facts/companies").json() == {"status": "not_connected", "companies": []}
    found = api.post("/api/v1/facts", json={"company": "가나", "as_of": "2023-08-19", "question": "이율은?"}).json()
    assert found["status"] == "not_connected" and found["items"] == [] and not found["by_meaning"]
