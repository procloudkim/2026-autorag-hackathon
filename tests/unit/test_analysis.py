from dataclasses import replace

from riskgraph.application.analysis import Analysis, Evidence


class Ports:
    def __init__(self):
        self.calls = []

    def etl(self):
        return {"status": "ready", "run_id": "fixture", "namespace": "fixture"}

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

    def extract(self, evidence):
        return "responded", {"claims": [{"evidence_id": item.evidence_id, "quote": item.quote} for item in evidence]}, None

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
    assert result["coverage"]["evidence"]["candidate_document_ids"] == ["d1"]
    assert result["coverage"]["evidence"]["candidate_document_count"] == 1
    assert ("graph", "2023-01-01", {"e1"}, ["e1"]) in ports.calls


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


def test_only_openai_quotes_matching_their_original_id_reach_qwen():
    class SelectionPorts(ConditionalPorts):
        def extract(self, evidence):
            return "responded", {"claims": [
                {"evidence_id": "e1", "quote": self.quote},
                {"evidence_id": "unknown", "quote": self.quote},
                {"evidence_id": "e1", "quote": "발췌에 없는 긍정 결론은 받아들이지 않습니다."},
            ]}, {"response_model": "gpt-4.1-mini-test"}

        def generate(self, company, cutoff, question, evidence):
            assert [(item.evidence_id, item.quote) for item in evidence] == [("e1", self.quote)]
            return "responded", {
                "status": "supported", "claims": [{"evidence_id": "e1", "quote": self.quote}],
            }, None

    result = Analysis(SelectionPorts()).analyze("회사", "2023-01-01", "조건은?")
    assert result["coverage"]["openai"]["status"] == "verified"
    assert result["coverage"]["openai"]["rejected_count"] == 2
    assert result["coverage"]["qwen"]["status"] == "verified"


def test_openai_with_no_valid_quotes_keeps_sources_but_skips_qwen():
    class UnusablePorts(ConditionalPorts):
        def extract(self, evidence):
            return "responded", {"claims": [{"evidence_id": "wrong", "quote": self.quote}]}, None

        def generate(self, *args):
            raise AssertionError("Qwen must not receive unverified extracts")

    result = Analysis(UnusablePorts()).analyze("회사", "2023-01-01", "조건은?")
    assert result["cards"][0]["citations"][0]["evidence_id"] == "e1"
    assert result["coverage"]["openai"]["status"] == "unverified_output"
    assert result["coverage"]["qwen"]["status"] == "not_run_no_verified_selection"


def test_unbuilt_etl_returns_waiting_state_even_when_legacy_manifest_exists(monkeypatch, tmp_path):
    from riskgraph.adapters import analysis_runtime
    from riskgraph.application.analysis import analyze

    (tmp_path / "data").mkdir()
    (tmp_path / "data/manifest.jsonl").write_text('{"status":"verified"}\n')
    monkeypatch.setattr(analysis_runtime, "ROOT", tmp_path)
    result = analyze("회사", "2023-01-01", "조건은?")
    assert result["coverage"]["etl"]["status"] == "not_ready"
    assert result["coverage"]["autorag"]["status"] == "not_run"
    assert result["cards"] == []


def test_graph_lineage_rejects_a_fabricated_edge_even_with_an_existing_id():
    from riskgraph.adapters.analysis_runtime import linked_edges

    evidence = replace(Ports().evidence()[0], original_sha256="a" * 64,
                       relations=(("회사", "HAS", "계약"), ("계약", "REQUIRES", "조건")))
    metadata = {
        "source_url": evidence.source_url, "source_sha256": evidence.original_sha256,
        "document_id": evidence.document_id, "published_at": evidence.published_at,
        "page": evidence.source_page, "location": evidence.location,
        "start_offset": evidence.original_start, "end_offset": evidence.original_end, "quote": evidence.quote,
    }
    approved = {"entities": ["회사", "계약", "조건"], "relations": ["RG_ETL_HAS", "REQUIRES"],
                "evidence_ids": ["e1", "e1"], "lineage": [metadata, metadata]}
    lineage = linked_edges(approved, {"e1": evidence})
    assert lineage[0]["source_sha256"] == "a" * 64
    assert lineage[0]["kind"] == "HAS"
    invented = {**approved, "relations": ["HAS", "CAUSES"]}
    assert linked_edges(invented, {"e1": evidence}) is None


def test_graph_does_not_paper_over_a_mismatched_source_hash():
    from riskgraph.adapters.analysis_runtime import linked_edges

    witness = replace(Ports().evidence()[0], original_sha256="a" * 64, original_start=8,
                      original_end=37, source_page=1,
                      relations=(("회사", "HAS", "계약"), ("계약", "REQUIRES", "조건")))
    metadata = {
        "source_url": witness.source_url, "source_sha256": "b" * 64, "document_id": witness.document_id,
        "published_at": witness.published_at, "page": 1, "location": witness.location,
        "start_offset": 8, "end_offset": 37, "quote": witness.quote,
    }
    path = {"entities": ["회사", "계약", "조건"], "relations": ["HAS", "REQUIRES"],
            "evidence_ids": ["e1", "e1"], "lineage": [metadata, metadata]}
    assert linked_edges(path, {"e1": witness}) is None


def test_document_section_paths_are_provenance_not_risk():
    class DisclosurePorts(Ports):
        def paths(self, company, cutoff, allowed, seeds):
            return [{"entities": ["회사", "공시", "본문"], "relations": ["FILED_DISCLOSURE", "HAS_SOURCE_SECTION"],
                     "evidence_ids": ["e1", "e1"]}]

    card, = Analysis(DisclosurePorts()).analyze("회사", "2023-01-01", "원문은?")["cards"]
    assert card["path_kind"] == "provenance"
    assert card["status"] == "source_provenance"
    assert "risk_trigger" not in card


def test_qwen_can_select_a_verified_id_without_retyping_the_quote():
    class ReferencePorts(ConditionalPorts):
        def generate(self, company, cutoff, question, evidence):
            return "responded", {"status": "supported", "evidence_ids": ["e1"]}, None

    result = Analysis(ReferencePorts()).analyze("회사", "2023-01-01", "조건은?")
    assert result["coverage"]["qwen"]["status"] == "verified"
    assert result["coverage"]["qwen"]["selection_mode"] == "evidence_ids"
    assert result["cards"][0]["generated_claims"] == [{"evidence_id": "e1", "quote": ConditionalPorts.quote}]


def test_openai_selects_a_bounded_span_id_and_citation_uses_original_offsets():
    class SpanPorts(ConditionalPorts):
        def evidence(self):
            return [replace(super().evidence()[0], original_start=100,
                            quote="배경 설명입니다. " + self.quote,
                            original_end=100 + len("배경 설명입니다. " + self.quote))]

        def extract(self, evidence):
            selected = next(item for item in evidence if item.quote == self.quote)
            return "responded", {"span_ids": [selected.segment_id, "invented-segment"]}, None

        def generate(self, company, cutoff, question, evidence):
            assert [(item.evidence_id, item.quote) for item in evidence] == [("e1", self.quote)]
            return "responded", {"status": "supported", "evidence_ids": ["e1"]}, None

    result = Analysis(SpanPorts()).analyze("회사", "2023-01-01", "평가 수익률은?")
    selected, = result["coverage"]["openai"]["verified_evidence"]
    assert selected["source_span"] == [100 + len("배경 설명입니다. "), 100 + len("배경 설명입니다. " + SpanPorts.quote)]
    assert result["coverage"]["openai"]["rejected_count"] == 1
    assert result["coverage"]["qwen"]["status"] == "verified"


def test_duplicate_source_offsets_keep_risk_id_and_offer_the_table_total():
    from riskgraph.application.analysis import offered_segments

    text = (
        "1 주식회사 가 주식담보 900주 조건부 담보계약 "
        "2 주식회사 가 주식담보 800주 조건부 담보계약 "
        "3 주식회사 가 주식담보 700주 조건부 담보계약 "
        "합계(주식등의 수) 2,400주 합계(비율) 28.52"
    )
    risk = replace(Ports().evidence()[0], quote=text, original_start=40, original_end=40+len(text),
                   original_sha256="a" * 64)
    provenance = replace(risk, evidence_id="same-source-section")
    offered = offered_segments([provenance, risk], "주식담보계약 내용과 지분 관계는?", {"e1"})
    assert {s.evidence_id for s in offered.values()} == {"e1"}
    assert any("합계(주식등의 수)" in s.quote for s in offered.values())
