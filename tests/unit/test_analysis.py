from dataclasses import replace

from riskgraph.application.analysis import (
    Analysis, AnalysisUnavailable, Evidence, GraphLineageMismatch, offered_segments, verified_selections,
)


class Ports:
    def __init__(self):
        self.calls = []

    def etl(self):
        return {"status": "ready", "run_id": "fixture", "namespace": "fixture"}

    def catalog(self, **_):
        raise AssertionError("only a question about a stored total reads the fact store")

    standing_facts = catalog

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


class PledgePorts(Ports):
    """The filing of the cited evidence also has its contract table in the fact store."""
    question = "담보로 맡긴 회사 주식은 모두 몇 주인가요?"
    contract = {"document_id": "d1", "table_no": 1, "row_no": 1, "item_path": "", "row_key": "1"}
    form = {"base_form": "주식등의대량보유상황보고서(일반)", "form": "주식등의대량보유상황보고서(일반)", "reporter": "주식회사 나법인",
            "published_at": "2023-01-01", "source_url": "https://example.org/report"}

    def rows(self):
        shares = {**self.contract, "column_name": "주식등의 수", "value_text": "1,000", "value_number": 1000}
        total = {**self.contract, "row_no": 2, "item_path": "합계(주식등의 수)", "row_key": None, "column_name": None,
                 "value_text": "1,000", "value_number": 1000}
        kind = {**self.contract, "column_name": "계약의 종류", "value_text": "근질권설정"}
        return [{**row, **self.form, "current_cells": [shares, total]} for row in (shares, kind, total)]

    def catalog(self, company, day):
        return self.rows()

    def standing_facts(self, item, column, **_):
        return [row for row in self.rows() if row["item_path"] == item and column in (None, row["column_name"])]


def test_a_stored_total_is_answered_even_when_search_or_graph_is_down():
    class SearchDown(PledgePorts):
        def search(self, *_):
            raise AnalysisUnavailable

    class GraphDown(PledgePorts):
        def paths(self, *_):
            raise GraphLineageMismatch

    for ports, part, status in ((SearchDown(), "autorag", "unavailable"), (GraphDown(), "graph", "inconsistent_lineage")):
        result = Analysis(ports).analyze("회사", "2023-01-01", ports.question)
        assert result["coverage"][part]["status"] == status and result["cards"] == []
        found = result["pledged_total"]
        assert (found["status"], found["value"], found["document_id"], found["published_at"]) == ("answered", "1,000", "d1", "2023-01-01")


def test_a_total_is_withheld_when_its_filing_cannot_be_cited():
    class OtherFiling(PledgePorts):
        contract = {**PledgePorts.contract, "document_id": "d9"}

    class UnverifiedExcerpt(PledgePorts):
        def evidence(self):
            return [replace(item, quote="") for item in super().evidence()]

    for ports in (OtherFiling(), UnverifiedExcerpt()):
        assert Analysis(ports).analyze("회사", "2023-01-01", ports.question)["pledged_total"] == {"status": "undecided"}


def test_the_largest_shareholder_is_read_from_the_cover_of_the_same_filing():
    class Cover(PledgePorts):
        holder = "나법인"

        def evidence(self):
            return [replace(item, relations=(("회사", "HAS_MAJOR_SHAREHOLDER", self.holder),)) for item in super().evidence()]

    class OtherHolder(Cover):
        holder = "다법인"

    question = "최대주주가 담보로 맡긴 회사 주식은 모두 몇 주인가요?"
    found = [Analysis(ports).analyze("회사", "2023-01-01", question)["pledged_total"]["status"] for ports in (Cover(), OtherHolder(), PledgePorts())]
    assert found == ["answered", "undecided", "undecided"]


def test_a_missing_fact_store_is_named_and_leaves_the_cards_alone():
    class NoStore(PledgePorts):
        def catalog(self, **_):
            raise AnalysisUnavailable

    connected, missing = [Analysis(ports).analyze("회사", "2023-01-01", PledgePorts.question) for ports in (PledgePorts(), NoStore())]
    assert missing["pledged_total"] == {"status": "not_connected"}
    assert missing["cards"] == connected["cards"] != []


def test_other_questions_carry_no_stored_total():
    assert Analysis(Ports()).analyze("회사", "2023-01-01", "계약의 조건은?")["pledged_total"] is None


def test_rows_with_personal_details_are_never_offered_to_a_model():
    company = "1 주식회사 가나 본인 134-81-32459 의결권있는 주식 800 은행 근질권설정"
    total = "합계(주식등의 수) 1,000 합계(비율) 10.00 -"
    table = ("가. 계약 내용 연번 성명 (명칭) 보고자와의 관계 생년월일 또는 사업자등록번호 등 주식등의 수 계약의 종류 " + company
             + " 2 주식회사 다라 특별관계자 110-81-00000 의결권있는 주식 150 은행 근질권설정"
             + " 3 홍길동 임원 800101 의결권있는 주식 50 은행 근질권설정 " + total)
    item = replace(Ports().evidence()[0], quote=table)
    assert {span.quote for span in offered_segments([item], "담보로 맡긴 주식은?", {"e1"}).values()} == {company, total}


def test_a_sentence_cut_by_the_storage_slices_is_not_offered():
    head, whole, tail = "하는 경우에는 상환을 늦춘다.", "회사는 지급기일 전에 상환할 수 있다.", "단, 지급기일 이후의 이자는 계"
    full = f"{head} {whole} " + "가" * (900 - len(f"{head} {whole} . {tail}")) + f". {tail}"
    trimmed = full.replace("가가", "가", 1)  # the character at the cut was a space

    def kept(start, quote):
        item = replace(Ports().evidence()[0], evidence_id=f"DART-1-e0-0123456789ab-{start}", quote=quote,
                       original_start=start, original_end=start + len(quote))
        return {span.quote for span in offered_segments([item], "지급기일 상환 이자는?", {"e1"}).values()}

    assert (len(full), kept(0, full), kept(0, trimmed)) == (900, {head, whole}, {head, whole})
    assert (kept(900, full), kept(1800, f"{head} {whole} {tail}")) == ({whole}, {whole, tail})


def test_a_planned_date_keeps_the_word_that_says_it_is_planned():
    item = replace(Ports().evidence()[0], quote="담보권자는 가나은행이다. 대환 실행일(상환일)은 2023.05.10. 예정")
    quotes = {span.quote for span in offered_segments([item], "대환 실행일은?", {"e1"}).values()}
    assert quotes == {"담보권자는 가나은행이다.", "대환 실행일(상환일)은 2023.05.10. 예정"}


def test_the_answering_model_cannot_drop_the_word_that_says_a_date_is_planned():
    class Planned(ConditionalPorts):
        quote = "대환 실행일(상환일)은 2023.05.10. 예정"
        answered = quote

        def generate(self, company, cutoff, question, evidence):
            return "responded", {"status": "supported", "claims": [{"evidence_id": "e1", "quote": self.answered}]}, None

    class Shortened(Planned):
        answered = "대환 실행일(상환일)은 2023.05.10."

    found = [Analysis(ports).analyze("회사", "2023-01-01", "대환 실행일은?")["coverage"]["qwen"]["status"] for ports in (Planned(), Shortened())]
    assert found == ["verified", "unverified_output"]


def test_a_quote_that_drops_its_condition_is_not_a_citation():
    whole = "무용성 평가 결과가 부정적일 경우 투자자는 조기상환을 청구할 수 있다."
    item = replace(Ports().evidence()[0], quote=whole)
    offered = offered_segments([item], "조기상환 조건은?", {"e1"})
    cut = {"claims": [{"evidence_id": "e1", "quote": "투자자는 조기상환을 청구할 수 있다."}]}
    assert verified_selections(cut, offered) == ({}, 1)
    assert verified_selections({"claims": [{"evidence_id": "e1", "quote": whole}]}, offered)[0]["e1"].quote == whole
