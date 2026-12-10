from dataclasses import replace

from riskgraph.application.analysis import Analysis, Evidence


class Ports:
    def __init__(self):
        self.calls = []

    def evidence(self):
        return [
            Evidence("e1", "d1", "공식 보고서", "2023-01-01", "https://example.org/report",
                     "p. 2", "조건이 성립하면 의무가 발생할 수 있습니다.", {"a": "회사"}, "risk"),
        ]

    def search(self, company, question, allowed):
        self.calls.append(("search", set(allowed)))
        return ["e1"], ["minsync-bm25"], False

    def paths(self, company, cutoff, allowed, seeds):
        self.calls.append(("graph", cutoff, set(allowed), seeds))
        return [{"entities": ["회사", "계약", "조건"], "relations": ["HAS", "REQUIRES"],
                 "evidence_ids": ["e1", "e1"]}]

    def generate(self, company, cutoff, question, evidence):
        return "unverified_missing_key", None, None


def test_graph_and_original_citation_survive_missing_qwen_key():
    ports = Ports()
    result = Analysis(ports).analyze("회사", "2023-01-01", "계약의 조건은?")
    card, = result["cards"]
    assert card["citations"][0]["evidence_id"] == "e1"
    assert card["graph_path"]["entities"] == ["회사", "계약", "조건"]
    assert result["coverage"]["qwen"]["status"] == "unverified_missing_key"
    assert result["coverage"]["graph"]["status"] == "ok"
    assert ("graph", "2023-01-01", {"e1"}, ["e1"]) in ports.calls


def test_public_entrypoint_can_load_default_ports(monkeypatch, tmp_path):
    from riskgraph.adapters import analysis_runtime
    from riskgraph.application.analysis import analyze

    data = tmp_path / "data"
    data.mkdir()
    (data / "manifest.jsonl").touch()
    monkeypatch.setattr(analysis_runtime, "ROOT", tmp_path)
    result = analyze("회사", "1900-01-01", "계약의 조건은?")
    assert result["cards"] == []
    assert result["coverage"]["evidence"]["status"] == "no_evidence"


class ConditionalPorts(Ports):
    quote = "평가 결과가 부정적일 경우, 채권의 만기보장수익률은 연복리 6.0%로 상향조정된다."

    def evidence(self):
        return [replace(super().evidence()[0], quote=self.quote)]

    def generate(self, company, cutoff, question, evidence):
        return "responded", {
            "status": "supported",
            "claims": [{"evidence_id": "e1", "quote": "채권의 만기보장수익률은 연복리 6.0%로 상향조정된다."}],
        }, None


def test_condition_and_impact_are_quoted_without_accepting_a_decontextualized_claim():
    result = Analysis(ConditionalPorts()).analyze("회사", "2023-01-01", "평가 결과는?")
    card, = result["cards"]
    assert card["risk_trigger"] == "평가 결과가 부정적일 경우"
    assert card["potential_impact"] == "채권의 만기보장수익률은 연복리 6.0%로 상향조정된다."
    assert card["conditional_evidence_id"] == "e1"
    assert result["coverage"]["qwen"]["status"] == "unverified_output"


def test_day_before_disclosure_never_calls_retrieval():
    ports = Ports()
    result = Analysis(ports).analyze("회사", "2022-12-31", "계약의 조건은?")
    assert result["cards"] == []
    assert result["coverage"]["evidence"]["status"] == "no_evidence"
    assert ports.calls == []


def test_qwen_can_select_an_entire_cited_conditional_sentence():
    class GroundedPorts(ConditionalPorts):
        def generate(self, company, cutoff, question, evidence):
            return "responded", {
                "status": "supported", "claims": [{"evidence_id": "e1", "quote": self.quote}],
            }, {"response_model": "qwen-test", "purpose": "grounded_evidence_generation"}

    result = Analysis(GroundedPorts()).analyze("회사", "2023-01-01", "평가 결과는?")
    assert result["coverage"]["qwen"]["status"] == "verified"
    assert result["coverage"]["qwen"]["verified_excerpt"]["evidence_id"] == "e1"
    assert result["cards"][0]["generated_claims"] == [{"evidence_id": "e1", "quote": ConditionalPorts.quote}]


def test_execution_links_actual_search_evidence_but_missing_key_has_no_qwen_call():
    from uuid import UUID

    result = Analysis(Ports()).analyze("회사", "2023-01-01", "계약의 조건은?")
    assert UUID(result["execution"]["id"]).version == 4
    search = result["coverage"]["autorag"]
    assert search["call"]["started_at"].endswith("Z") and search["call"]["elapsed_ms"] >= 0
    assert search["retrieved_sources"] == [{
        "evidence_id": "e1", "document_id": "d1", "title": "공식 보고서",
        "location": "p. 2", "source_url": "https://example.org/report", "published_at": "2023-01-01",
    }]
    assert result["coverage"]["qwen"]["call"] is None
    assert result["execution"]["cpu_embedding"]["status"] == "not_used"
