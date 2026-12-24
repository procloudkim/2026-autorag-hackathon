from dataclasses import replace

import pytest

from riskgraph.application.analysis import (
    Analysis, AnalysisUnavailable, Evidence, GraphLineageMismatch, TableRow, added_names, call_tokens, largest_holder, offered_segments,
    verified_selections,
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


def cover(day, holder):
    return replace(Ports().evidence()[0], evidence_id=f"{day}-{holder}", document_id=f"{day}-{holder}", published_at=day,
                   relations=(("회사", "HAS_MAJOR_SHAREHOLDER", holder),))


def holders_report(day, *rows, title="5. 최대주주등 주식소유현황(총괄현황)"):
    """A 최대주주등소유주식변동신고서: its title belongs to the company, and its last table lists the holders."""
    table = replace(laid_out("국적 최대주주 및 발행회사와의 관계", *([row, (), 1, title] for row in rows), start=900),
                    document_id="report", published_at=day)
    return [replace(table, relations=(("회사", "FILED_DISCLOSURE", "신고서"),), rows=()), table]


def test_the_newest_filing_by_the_day_tells_who_the_largest_shareholder_is():
    person = "홍길동 생년월일 800101 남 국내(개인) 대한민국 본인 - - 500 5.00"
    itself, relative = ("주식회사 나법인 사업자등록번호 134-81-00000 해당없음 국내(법인) 대한민국 본인 - - 800 8.00",
                        "다법인 사업자등록번호 110-81-00000 해당없음 국내(법인) 대한민국 계열회사 - - 100 1.00")
    report = holders_report("2023-05-11", relative, itself, "합계 900 9.00")
    assert [largest_holder(report, "회사", day) for day in ("2023-05-10", "2023-05-11")] == [None, "나법인"]
    assert largest_holder(report, "다른회사", "2023-05-11") is None
    assert largest_holder(holders_report("2023-05-11", itself, title="4. 개인별 세부변동사항"), "회사", "2023-05-11") is None
    assert largest_holder(holders_report("2023-05-11", person), "회사", "2023-05-11") is None  # a person is not read
    changed = [*report, cover("2023-08-18", "라법인")]
    assert [largest_holder(changed, "회사", day) for day in ("2023-08-17", "2023-08-18")] == ["나법인", "라법인"]
    assert largest_holder([*report, cover("2023-05-11", "나법인")], "회사", "2023-05-11") == "나법인"
    assert largest_holder([*report, cover("2023-05-11", "라법인")], "회사", "2023-05-11") is None  # two filings of one day differ


def test_the_total_is_answered_for_the_largest_shareholder_that_the_filings_name():
    class Told(PledgePorts):
        def __init__(self, *more):
            super().__init__()
            self.more = more

        def evidence(self):
            return [*super().evidence(), *(replace(item, entities={"issuer": "회사"}) for item in self.more)]

    question, by = "최대주주가 담보로 맡긴 회사 주식은 모두 몇 주인가요?", "2023-01-01"
    found = [Analysis(ports).analyze("회사", by, question)["pledged_total"]["status"]
             for ports in (Told(cover("2022-12-01", "나법인")), Told(cover("2022-12-01", "다법인")),
                           Told(cover("2022-12-01", "나법인"), cover("2022-12-20", "다법인")), Told(cover("2023-01-02", "나법인")), PledgePorts())]
    assert found == ["answered", "undecided", "undecided", "undecided", "undecided"]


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
    titles = "가. 계약 내용 연번 성명 (명칭) 보고자와의 관계 생년월일 또는 사업자등록번호 등 주식등의 수 계약의 종류"
    assert {span.quote for span in offered_segments([item], "담보로 맡긴 주식은?", {"e1"}).values()} == {titles, company, total}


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


def two_slices(row, following="회사는 공시로 알린다."):
    """A page whose table row runs from the first stored slice into the second one, 20 characters before the cut."""
    opening = "가" * 855 + ". 계약은 다음과 같다. "
    text = f"{opening}{row} {following}"
    start, end = len(opening), len(opening) + len(row)
    assert start < 890 < 900 < end
    return {f"DART-1-e0-0123456789ab-{offset}": replace(
        Ports().evidence()[0], evidence_id=f"DART-1-e0-0123456789ab-{offset}", quote=part.strip(), rows=(TableRow(start, end, True),),
        original_start=offset + len(part) - len(part.lstrip()), original_end=offset + len(part.rstrip()), original_sha256="b" * 64)
        for offset, part in ((0, text[:900]), (900, text[900:]))}, (start, end)


@pytest.mark.parametrize("chosen", [(0,), (900,), (0, 900)])
def test_a_table_row_cut_between_two_stored_slices_is_offered_whole_and_once(chosen):
    row = "농협은행 2023.06.20부터 2023.09.20까지 5,000,000,000원 이자율 6.50"
    stored, place = two_slices(row)
    evidence = [stored[f"DART-1-e0-0123456789ab-{offset}"] for offset in chosen]
    offered = [span for span in offered_segments(evidence, "농협은행 이자율은?", set(), stored).values() if "6.50" in span.quote]
    assert [(span.evidence_id, row in span.quote) for span in offered] == [(evidence[0].evidence_id, True)]
    assert offered[0].original_start <= place[0] and offered[0].original_end >= place[1]
    assert len(offered[0].quote) == offered[0].original_end - offered[0].original_start
    alone = offered_segments(evidence[:1], "농협은행 이자율은?", set()).values()  # the other slice is not eligible or not intact
    assert not any("농협은행" in span.quote or "6.50" in span.quote for span in alone)


def test_a_cut_row_that_tells_of_a_person_stays_out_although_each_half_looks_harmless():
    stored, _ = two_slices("3 홍길동 임원 서울시 어느 구 생년월일 800101 의결권있는 주식 50주")
    assert not any("홍길동" in span.quote or "800101" in span.quote for span in offered_segments(list(stored.values()), "주식은?", set(), stored).values())


def test_a_sentence_cut_between_two_stored_slices_is_offered_whole():
    text = "가" * 860 + ". 평가 결과가 부정적일 경우에는 만기보장수익률을 연복리 6.0%로 올린다. 회사는 이를 알린다."
    parts = ((0, text[:900].strip()), (900, text[900:].strip()))
    stored = {f"DART-1-e0-0123456789ab-{offset}": replace(Ports().evidence()[0], evidence_id=f"DART-1-e0-0123456789ab-{offset}", quote=part,
                                                       original_start=text.index(part), original_end=text.index(part) + len(part)) for offset, part in parts}
    first, _ = stored.values()
    assert [span.quote for span in offered_segments([first], "만기보장수익률은?", set(), stored).values()] == ["평가 결과가 부정적일 경우에는 만기보장수익률을 연복리 6.0%로 올린다."]


def test_nothing_that_stands_only_in_the_neighbouring_slice_is_offered():
    stored, _ = two_slices("농협은행 2023.06.20부터 2023.09.20까지 5,000,000,000원 이자율 6.50", "회사는 이 계약을 공시로 알린다.")
    first, second = stored.values()
    assert "공시로" in second.quote and "공시로" not in first.quote
    assert not any("공시로" in span.quote for span in offered_segments([first], "공시로 알린 계약은?", set(), stored).values())


def laid_out(*parts, start=0, may_quote=True):
    """Page text and its table rows as the adapter reads them: a plain string is running text, a list is one row.
    The second item of a list holds the column names that stand above the row, the third the number of its table."""
    rows, position = [], start
    for part in parts:
        words = part if isinstance(part, str) else part[0]
        if isinstance(part, list):
            rows.append(TableRow(position, position + len(words), may_quote, *part[1:]))
        position += len(words) + 1
    text = " ".join(part if isinstance(part, str) else part[0] for part in parts)
    return replace(Ports().evidence()[0], quote=text, original_start=start, original_end=start + len(text),
                   original_sha256="a" * 64, rows=tuple(rows))


def test_a_quote_on_the_screen_hides_birth_dates_and_phone_numbers():
    quote = laid_out(["홍길동 800101 1,000 주주"], ["담당자 김가나 02-1234-5678 2023-06-14 6,703,398"]).citation()["quote"]
    assert quote == "홍길동 ****** 1,000 주주 담당자 김가나 **-****-**** 2023-06-14 6,703,398"


def test_a_table_row_is_offered_whole_together_with_its_header():
    header, value, note = "회차 상장여부 조정전 전환가액 (원) 조정후 전환가액 (원)", "30 비상장 70,111 57,200", "조정 근거 " + "가" * 290
    item = laid_out("1. 조정에 관한 사항", [header], [value], [note], [note], start=100)
    offered = list(offered_segments([item], "조정후 전환가액은 얼마인가요?", {"e1"}).values())
    assert [span.quote for span in offered] == [f"1. 조정에 관한 사항 {header} {value}", note, note]
    assert all(item.quote[span.original_start - 100:span.original_end - 100] == span.quote for span in offered)


def test_a_header_goes_with_its_own_table_and_not_with_the_table_before():
    above = "1 농협은행 1,666,667 " + "가" * 200
    below = "1 10,000,000,000 5.72 " + "나" * 100
    page = laid_out(["연번 계약 상대방 주식 수"], [above], "다. 추가 기재사항", ["연번 대출금액 이자율", (), 1], [below, ("대출금액", "이자율"), 1])
    assert {span.quote for span in offered_segments([page], "농협은행 대출금액과 이자율은?", set()).values()} == {
        f"연번 계약 상대방 주식 수 {above}", f"다. 추가 기재사항 연번 대출금액 이자율 {below}"}


def test_short_neighbouring_tables_stay_together():
    cover = laid_out(["보고자 : (주)가나금속"], "요약정보", ["발행회사명 (주)다라제지", (), 1], ["발행회사와의 관계 최대주주", (), 1])
    assert [span.quote for span in offered_segments([cover], "최대주주는 누구인가요?", set()).values()] == [cover.quote]


def test_a_table_row_cut_by_the_storage_slices_is_not_offered():
    whole = "3. 금전대여 목적 전환사채 일부 상환"
    page = laid_out(["2. 금전대여 내역 대여금액(원) 9,000,000,000"], [whole], ["4. 이사회결의일(결정일) 2023-08-10"])
    first, last = page.rows[0].start + 9, page.rows[2].end - 6
    item = replace(page, evidence_id=f"DART-1-e0-0123456789ab-{first}", quote=page.quote[first:last],
                   original_start=first, original_end=first + 900)
    assert {span.quote for span in offered_segments([item], "대여 목적은?", set()).values()} == {whole}

    share = laid_out([whole], ["(주)가나홀딩스 6,646,007 19.03 7,944,077"], start=900)
    end = share.quote.index("19.") + 3  # the cut falls inside 19.03, so the slice ends with what looks like a full stop
    item = replace(share, evidence_id="DART-1-e0-0123456789ab-900", quote=share.quote[:end], original_end=900 + 900)
    assert {span.quote for span in offered_segments([item], "지분율은?", set()).values()} == {whole}


def test_a_table_about_people_is_not_offered_in_any_form():
    item = laid_out("소송 현황은 다음과 같다.", ["1 홍길동 가나건설 하자보수금 청구소송 90 1심 진행중"], may_quote=False)
    assert {span.quote for span in offered_segments([item], "소송 현황은?", {"e1"}).values()} == {"소송 현황은 다음과 같다."}


def test_the_passage_that_answers_is_offered_even_from_the_last_of_many_sources():
    def source(number, *rows):
        return replace(laid_out(*([row] for row in rows)), evidence_id=f"e{number}", original_sha256=f"{number:x}" * 64)

    general = [source(number, f"대양금속이 맡긴 영풍제지 주식 계약 {number} " + "가" * 280) for number in range(9)]
    pledge = source(9, "3 대양금속 1,666,667 농협은행 2023.05.10 " + "나" * 280, "2 대양금속 8,325,000 대구은행 2023.05.10 " + "다" * 280)
    offered = list(offered_segments([*general, pledge], "대양금속이 대구은행에 맡긴 영풍제지 주식은 몇 주인가요?", set()).values())
    assert "대구은행" in offered[0].quote  # 대구은행에 in the question still finds 대구은행 in the table
    assert len({span.evidence_id for span in offered}) > 4 and 2000 < sum(len(span.quote) for span in offered) <= 2400


def test_a_row_far_below_its_header_is_found_by_its_column_names():
    names = ("계약 상대방", "대출금액", "이자율", "계약 기간")
    contracts = [[f"{number} (주)가나금속 {number},000,000,000 {number}.5 " + "가" * 300, names] for number in range(1, 5)]
    notes = [[f"{number} 금액과 기간은 아래 설명을 본다 " + "나" * 300] for number in range(9)]
    for parts in ([*notes, *contracts], [*contracts, *notes]):
        offered = list(offered_segments([laid_out(*parts)], "계약별 대출금액과 이자율은 얼마인가요?", set()).values())
        assert all("가나금속" in span.quote for span in offered[:4]) and "가나금속" not in offered[4].quote


def test_the_filing_that_the_question_names_comes_first():
    row = ["이익잉여금 110,339,718 " + "가" * 290]
    quarter = replace(laid_out(row), evidence_id="quarter", title="분기보고서 (2023.03)", original_sha256="b" * 64)
    half = replace(laid_out(row), evidence_id="half", title="반기보고서 (2023.06)", original_sha256="c" * 64)
    for evidence in ([quarter, half], [half, quarter]):
        first, _ = offered_segments(evidence, "반기보고서에 적힌 이익잉여금은 얼마인가요?", set()).values()
        assert first.evidence_id == "half"


def test_what_a_graph_relation_rests_on_keeps_its_place_but_not_the_first_rank():
    def source(name, words):
        return replace(laid_out([words]), evidence_id=name, original_sha256=name[-1] * 64)

    found = [source(f"found-{number}", f"담보로 맡긴 주식 {number}주 " + "가" * 290) for number in range(9)]
    relation = source("relation-f", "기한의 이익을 잃으면 상환할 의무가 생긴다 " + "나" * 280)
    offered = list(offered_segments([*found, relation], "담보로 맡긴 주식은 몇 주인가요?", {"relation-f"}).values())
    assert relation.evidence_id not in {span.evidence_id for span in offered_segments([*found, relation], "담보로 맡긴 주식은 몇 주인가요?", set()).values()}
    assert offered[-1].evidence_id == "relation-f" and offered[0].evidence_id.startswith("found-")


def test_search_results_outside_the_graph_paths_reach_the_models():
    class SearchPorts(Ports):
        answer = "전환가액은 70,111원에서 57,200원으로 조정했습니다."

        def evidence(self):
            linked, = super().evidence()
            return [linked, *(replace(linked, evidence_id=f"found-{number}", quote=f"{number}번째 문장. {self.answer}") for number in range(40))]

        def search(self, company, question, allowed):
            return ["e1", *(f"found-{number}" for number in range(40))], ["minsync-bm25"], False

        def extract(self, evidence):
            self.offered = {item.evidence_id for item in evidence}
            return "responded", {"span_ids": [item.segment_id for item in evidence if item.quote == self.answer]}, None

        def generate(self, company, cutoff, question, evidence):
            return "responded", {"status": "supported", "evidence_ids": ["found-3"]}, None

    ports = SearchPorts()
    result = Analysis(ports).analyze("회사", "2023-01-01", "조정 후 전환가액은 얼마인가요?")
    assert ports.offered == {"e1", *(f"found-{number}" for number in range(29))}  # the first thirty search results
    assert [(quote["evidence_id"], quote["quote"]) for quote in result["selected"]] == [("found-3", ports.answer)]
    assert {source["evidence_id"] for card in result["cards"] for source in card["citations"]} == {"e1"}


def test_a_row_too_long_for_one_passage_is_offered_sentence_by_sentence():
    terms = "전환가액은 매 3개월마다 조정한다.", f"조정한 가액은 {'최초 ' * 150}가액의 70%를 하회할 수 없다.", "회사는 조정 내용을 공시한다."
    row = " ".join(terms)
    assert len(row) > 500 > len(terms[1])
    assert "".join(span.quote for span in offered_segments([laid_out([row])], "가액 조정은?", set()).values()).count("70%") == 1
    assert not offered_segments([laid_out([row], may_quote=False)], "가액 조정은?", set())


def test_a_question_in_everyday_words_finds_the_row_by_the_name_the_filing_gives_it():
    guarantee, other = laid_out(["채무보증금액 188,400,000,000"], start=0), laid_out(["보증을 서준 회사의 돈에 관한 설명"], start=500)
    ranked = lambda question: [span.quote for span in offered_segments([other, guarantee], question, set()).values()]  # noqa: E731
    assert ranked("보증 서준 돈은 얼마야?")[0] == "채무보증금액 188,400,000,000"


def test_an_item_that_the_question_names_word_for_word_counts_as_one_more_clue():
    named = laid_out(["2. 이율(%) 연 이자", (), 1, "", ("이율",)], start=0)
    letters = laid_out(["이율에 관한 이율표의 안내", (), 2, "", ("이율표의안내",)], start=100)
    assert [span.quote for span in offered_segments([letters, named], "이율을 알려 주세요", set()).values()][0] == "2. 이율(%) 연 이자"


def test_a_follow_up_takes_the_words_of_the_question_before_it_only_when_it_names_nothing_itself():
    loan, capital = laid_out(["단기차입금 5,000,000,000", (), 1, "", ("단기차입금",)]), laid_out(["자본총계 7,000,000,000", (), 2, "", ("자본총계",)], start=100)
    first = lambda question: next(iter(offered_segments([loan, capital], f"이전 질문: 빌린 돈은 얼마야?\n후속 질문: {question}", set()).values())).quote  # noqa: E731
    assert added_names("이전 질문: 빌린 돈은 얼마야?\n후속 질문: 언제까지야?", [loan, capital]) == added_names("빌린 돈은 얼마야?", []) != []
    assert added_names("이전 질문: 빌린 돈은 얼마야?\n후속 질문: 자본총계는?", [loan, capital]) == []
    assert added_names("이전 질문: 빌린 돈은 얼마야?\n후속 질문: 보증 서준 돈은?", [loan, capital])[0] == "채무보증금액"
    assert first("그건 얼마야?") == loan.quote and first("자본총계는 얼마야?") == capital.quote


def test_a_follow_up_that_names_only_a_period_or_a_ratio_asks_about_the_same_subject():
    debtor = laid_out(["전년도 3,000,000 1,000,000", (), 1, "채무자의 요약 재무상황", ("전년도", "자기자본")])
    words = lambda question: added_names(f"이전 질문: 빌린 돈은 얼마야?\n후속 질문: {question}", [debtor])  # noqa: E731
    for question in ("전년도에는 얼마였어?", "지난 분기에는?", "자기자본 대비 몇 퍼센트야?"):
        assert "단기차입금" in words(question)
    assert words("자기자본은 얼마야?") == []


def test_a_question_for_the_separate_statement_is_not_answered_from_the_consolidated_one():
    consolidated = laid_out(["당기순손실 56,236,181,150", (), 1, "(1) 요약연결 재무정보", ("당기순손실",)])
    separate = replace(laid_out(["당기순손실 27,894,740,245", (), 2, "(2) 요약재무정보", ("당기순손실",)], start=100), evidence_id="e2")
    first = lambda question: next(iter(offered_segments([consolidated, separate], question, set()).values())).quote  # noqa: E731
    assert first("별도 기준 당기순손실은 얼마인가요?") == separate.quote  # this report calls its separate statement only 요약재무정보
    assert first("당기순손실은 얼마인가요?") == first("연결 당기순손실은 별도와 얼마나 다른가요?") == consolidated.quote


def test_an_item_that_only_the_consolidated_statement_has_is_still_found_beside_the_word_for_separate():
    only = laid_out(["투자부동산 9,000,000", (), 1, "(1) 요약연결 재무정보", ("투자부동산",)])
    others = [replace(laid_out([f"당기순손실 {number},894,740,245", (), 2, "(2) 요약재무정보", ("당기순손실",)], start=100 * number), evidence_id=f"other-{number}")
              for number in range(1, 9)]
    first = lambda question: next(iter(offered_segments([*others, only], question, set()).values())).quote  # noqa: E731
    assert first("투자부동산은 별도로 얼마야?") == only.quote  # 별도로: apart from that
    assert first("이전 질문: 별도 기준 매출액은 얼마야?\n후속 질문: 투자부동산은 얼마야?") == only.quote


def test_a_short_item_name_inside_the_one_that_the_question_names_does_not_count():
    asked = [replace(laid_out([f"기타비유동자산 {number},000,000", (), number, "", ("기타비유동자산",)], start=100 * number), evidence_id=f"asked-{number}")
             for number in range(1, 9)]
    other = laid_out(["4 2,000,000 12,000,000,000 주식회사 대양금속", ("기타",), 9], start=1000)
    first = lambda question: next(iter(offered_segments([other, *asked], question, set()).values())).quote  # noqa: E731
    assert first("기타비유동자산은 얼마야?").startswith("기타비유동자산") and first("기타는 얼마야?") == other.quote


def test_two_items_count_when_the_question_names_both_and_one_name_is_inside_the_other():
    rows = [replace(laid_out([f"{name} 1,000,000", (), 1, "", (name,)], start=start), evidence_id=name)
            for start, name in ((0, "유동자산"), (100, "비유동자산"))]
    other = laid_out(["유동부채 각각 1,000,000", (), 2, "", ("유동부채",)], start=200)
    ranked = [span.evidence_id for span in offered_segments([other, *rows], "유동자산과 비유동자산은 각각 얼마인가요?", set()).values()]
    assert set(ranked[:2]) == {"유동자산", "비유동자산"}


def test_a_question_for_a_number_prefers_the_passage_with_figures():
    words, figures = "이자율은 시장 금리를 기준으로 정한다고 적었다.", "이자율은 농협은행이 6.50, 대구은행이 7.20이라고 적었다."
    item = replace(Ports().evidence()[0], quote=f"{words} {figures}")
    first = lambda question: next(iter(offered_segments([item], question, set()).values())).quote  # noqa: E731
    assert first("이자율은 얼마인가요?") == first("이자율은 몇 %인가요?") == first("이자율은 언제 바뀌나요?") == figures
    assert first("이자율은 어떤가요?") == words


def test_the_search_gets_the_filing_words_and_the_model_gets_the_question_as_it_was_asked():
    class Asked(ConditionalPorts):
        def search(self, company, question, allowed):
            self.searched = question
            return super().search(company, question, allowed)

        def generate(self, company, cutoff, question, evidence):
            self.asked = question
            return super().generate(company, cutoff, question, evidence)

    ports, question = Asked(), "보증 서준 돈은 얼마야?"
    result = Analysis(ports).analyze("회사", "2023-01-01", question)
    words = result["filing_words"]
    assert words[0] == "채무보증금액" and ports.searched == " ".join((question, *words)) and ports.asked == question
    assert "채무보증금액" not in str(result["coverage"])  # the saved receipt leaves out the question and what tells of it
    assert Analysis(ports).analyze("회사", "2023-01-01", "평가 결과는?")["filing_words"] == [] and ports.searched == "평가 결과는?"


def test_overlapping_spans_do_not_send_the_same_row_twice():
    borrower, amount, purpose = ["1. 대여 상대 (주)가나금속"], ["2. 대여금액(원) 9,000,000,000"], ["3. 대여 목적 운영자금"]
    whole = replace(laid_out(borrower, amount, purpose), evidence_id="section")
    start = whole.rows[1].start
    risk = replace(whole, evidence_id="e1", quote=amount[0], original_start=start, original_end=start + len(amount[0]))
    assert {(span.evidence_id, span.quote) for span in offered_segments([whole, risk], "대여금액은?", {"e1"}).values()} == {
        ("e1", amount[0]), ("section", borrower[0]), ("section", purpose[0])}


def test_an_unchanged_page_is_parsed_once_and_a_changed_one_is_refused(tmp_path):
    from hashlib import sha256

    from riskgraph.adapters.analysis_runtime import original_page

    path = tmp_path / "page.html"
    path.write_text("<table><tr><td>금액</td><td>1,000</td></tr></table>", encoding="utf-8")
    sha = sha256(path.read_bytes()).hexdigest()
    assert original_page(path, 0, sha) is original_page(path, 0, sha)
    path.write_text("<table><tr><td>금액</td><td>9,000</td></tr></table>", encoding="utf-8")
    with pytest.raises(ValueError):
        original_page(path, 0, sha)


def test_the_page_reader_marks_where_each_table_row_is(tmp_path):
    from hashlib import sha256

    from riskgraph.adapters.analysis_runtime import original_page

    path = tmp_path / "page.html"
    path.write_text("<!-- note --><p>가.  계약</p><table><tr><th>성명</th><th>생년월일 또는<br>사업자등록번호</th></tr>"
                    "<tr><td>(주)<b>가나</b></td><td> 134-81-32459 </td></tr><tr><td></td></tr></table>끝"
                    "<table><tr><td>성명 홍길동</td><td>생년월일 800101</td></tr><tr><td>변동 1,000주</td></tr></table>")
    text, rows = original_page(path, 0, sha256(path.read_bytes()).hexdigest())
    assert text == "가. 계약 성명 생년월일 또는 사업자등록번호 (주) 가나 134-81-32459 끝 성명 홍길동 생년월일 800101 변동 1,000주"
    assert [(text[row.start:row.end], row.may_quote) for row in rows] == [
        ("성명 생년월일 또는 사업자등록번호", True), ("(주) 가나 134-81-32459", True),
        ("성명 홍길동 생년월일 800101", False), ("변동 1,000주", False)]


@pytest.mark.parametrize("born", ["800101", "19800101", "80.01.01", "2001-01-01"])
def test_a_row_without_a_company_number_under_the_mixed_column_is_about_a_person(tmp_path, born):
    from hashlib import sha256

    from riskgraph.adapters.analysis_runtime import original_page

    path = tmp_path / "page.html"
    path.write_text("<table><tr><th>성명</th><th>생년월일 또는<br>사업자등록번호 등</th><th>주식 수</th></tr>"
                    f"<tr><td>(주)가나</td><td>134-81-32459</td><td>1,000</td></tr><tr><td>홍길동</td><td>{born}</td><td>50</td></tr></table>")
    text, rows = original_page(path, 0, sha256(path.read_bytes()).hexdigest())
    assert [(text[row.start:row.end], row.may_quote) for row in rows][1:] == [("(주)가나 134-81-32459 1,000", True), (f"홍길동 {born} 50", False)]


def test_the_page_reader_names_the_columns_and_the_group_of_a_row(tmp_path):
    from hashlib import sha256

    from riskgraph.adapters.analysis_runtime import original_page

    path = tmp_path / "page.html"
    path.write_text("<table><tr><td rowspan='2'>전환에 관한 사항</td><td>전환비율 (%)</td><td>100</td></tr><tr><td>전환가액 (원)</td><td>70,111</td></tr></table>"
                    "<table><tr><th>연번</th><th>계약 상대방</th><th>대출금액</th></tr><tr><td></td><td></td><td></td></tr>"
                    "<tr><td>1</td><td>농협은행</td><td>5,000</td></tr><tr><td>2</td><td>대구은행</td><td>7,000</td></tr></table>")
    text, rows = original_page(path, 0, sha256(path.read_bytes()).hexdigest())
    assert [row.items for row in rows] == [("전환비율",), ("전환가액",), (), (), ()]  # a line number is no name
    assert [(text[row.start:row.end], row.names) for row in rows] == [
        ("전환에 관한 사항 전환비율 (%) 100", ()), ("전환가액 (원) 70,111", ("전환에 관한 사항",)),
        ("연번 계약 상대방 대출금액", ()), ("1 농협은행 5,000", ("계약 상대방", "대출금액")), ("2 대구은행 7,000", ("계약 상대방", "대출금액"))]


def test_a_row_carries_the_title_of_its_table_and_the_unit_line_that_stands_apart(tmp_path):
    from hashlib import sha256

    from riskgraph.adapters.analysis_runtime import original_page

    unit = "<table><tr><td>(단위 : 천원)</td></tr></table>"
    statement = "<table><tr><th>구 분</th><th>2023년</th><th>2022년</th></tr><tr><td>주당순이익</td><td>{}</td><td>{}</td></tr>" + f"<tr><td>{'긴 항목 ' * 40}</td><td>20</td><td>22</td></tr></table>"
    path = tmp_path / "page.html"
    path.write_text(f"<p>1. 요약재무정보</p><p>가. 요약 연결재무정보</p>{unit}{statement.format('1,076', '1,607')}<p>나. 요약 별도재무정보</p>{unit}{statement.format('779', '2,025')}"
                    f"<p>3. 담당자 연락처</p>{statement.format('1', '2')}<p>4. {'긴 설명입니다. ' * 12}</p>{statement.format('3', '4')}{statement.format('5', '6')}")
    text, rows = original_page(path, 0, sha256(path.read_bytes()).hexdigest())
    title = {text[row.start:row.end]: row.title for row in rows}
    assert title["주당순이익 1,076 1,607"] == "가. 요약 연결재무정보 (단위 : 천원)" and title["주당순이익 779 2,025"] == "나. 요약 별도재무정보 (단위 : 천원)"
    assert {title[f"주당순이익 {values}"] for values in ("1 2", "3 4", "5 6")} == {""}  # a contact, a whole paragraph and no text at all are no title
    page = replace(Ports().evidence()[0], quote=text, original_start=0, original_end=len(text), original_sha256="a" * 64, rows=rows)
    quotes = [span.quote for span in offered_segments([page], "별도 주당순이익은 얼마인가요?", set()).values()]
    assert quotes[0].startswith("나. 요약 별도재무정보 (단위 : 천원) 구 분") and not any("별도" in quote and "1,076" in quote for quote in quotes)
    lower = next(row for row in rows if text[row.start:row.end] == "주당순이익 779 2,025")
    row = replace(page, quote="주당순이익 779 2,025", original_start=lower.start, original_end=lower.end)
    assert row.citation()["names_above"] == ["나. 요약 별도재무정보 (단위 : 천원)", "2023년", "2022년"]


def test_an_item_number_stays_with_its_heading_and_a_date_stays_whole():
    items = ["5. 사채만기일 2024년 03월 21일", "6. 이자지급방법 본 사채의 이자는 매 3개월마다 후급한다.", "9-1. 옵션에 관한 사항은 '10. 기타 사항'을 참고한다.",
             "나. 변론기일은 2023. 6. 9. 오전이다."]
    item = replace(Ports().evidence()[0], quote=" ".join(items))
    assert [span.quote for span in offered_segments([item], "", {"e1"}).values()] == items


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


LENDING = "가나산업이 다라개발에 29,000,000,000원을 빌려주기로 결정했다."
CONDITION = "평가 결과가 부정적일 경우 만기보장수익률은 연복리 6.0%로 상향조정된다."


@pytest.mark.parametrize("claim", [
    {"evidence_id": "lending", "quote": LENDING},
    {"evidence_id": "invented", "quote": CONDITION},
    {"evidence_id": "condition", "quote": CONDITION.replace("6.0%", "6.0%p")},
    {"evidence_id": "condition", "quote": LENDING.replace("원을", "천원을")},
    {"evidence_id": "condition", "quote": "가나산업의 " + CONDITION},
    {"evidence_id": "condition", "quote": "평가 결과가 부정적이어서 만기보장수익률은 연복리 6.0%로 상향조정됐다."},
], ids=["not chosen by the first model", "unknown ID", "changed unit", "quote of another source", "changed subject", "condition told as a fact"])
def test_the_answering_model_can_only_repeat_a_chosen_quote(claim):
    class Answering(ConditionalPorts):
        def evidence(self):
            source = super().evidence()[0]
            return [replace(source, evidence_id="condition", quote=CONDITION), replace(source, evidence_id="lending", quote=LENDING)]

        def search(self, company, question, allowed):
            return ["condition", "lending"], ["fixture"], False

        def paths(self, company, cutoff, allowed, seeds):
            return [{**super().paths(company, cutoff, allowed, seeds)[0], "evidence_ids": ["condition", "lending"]}]

        def extract(self, evidence):
            return "responded", {"span_ids": [item.segment_id for item in evidence if item.evidence_id == "condition"]}, None

        def generate(self, company, cutoff, question, evidence):
            return "responded", {"status": "supported", "claims": [claim]}, None

    result = Analysis(Answering()).analyze("회사", "2023-01-01", "수익률은 어떻게 되나요?")
    assert result["coverage"]["openai"]["status"] == "verified" and result["coverage"]["qwen"]["status"] == "unverified_output"
    assert "selected" not in result and "generated_claims" not in result["cards"][0]
    assert [source["quote"] for source in result["cards"][0]["citations"]] == [CONDITION, LENDING]


def test_the_chosen_quotes_lead_the_answer_with_their_source_and_the_days_still_to_come():
    class Planned(ConditionalPorts):
        quote = "납입일은 2023-01-02이고 이사회결의일은 2022-12-30이다."

        def generate(self, company, cutoff, question, evidence):
            return "responded", {"status": "supported", "evidence_ids": ["e1"]}, None

    result = Analysis(Planned()).analyze("회사", "2023-01-01", "납입일은 언제인가요?")
    source = result["cards"][0]["citations"][0]
    assert result["selected"] == [{**source, "quote": Planned.quote, "later_days": ["2023-01-02"]}]
    assert Analysis(Planned()).analyze("회사", "2023-01-02", "납입일은 언제인가요?")["selected"] == [{**source, "quote": Planned.quote, "later_days": []}]


def test_a_verified_relation_gives_the_place_of_the_passage_it_quotes():
    class Linked(ConditionalPorts):
        quote = f"회사는 계약을 체결했다. {ConditionalPorts.quote}"

        def evidence(self):
            return [replace(super().evidence()[0], original_start=100, original_end=100 + len(self.quote))]

        def paths(self, *args):
            return [{**super().paths(*args)[0], "lineage": [{"from": "회사", "evidence_id": "e1", "source_span": [100, 100 + len(self.quote)]}]}]

        def extract(self, evidence):
            return "responded", {"span_ids": [item.segment_id for item in evidence if item.quote == ConditionalPorts.quote]}, None

    claim, = Analysis(Linked()).analyze("회사", "2023-01-01", "평가 결과는?")["coverage"]["graph"]["verified_claims"]
    assert (claim["from"], claim["verified_quote"]) == ("회사", ConditionalPorts.quote)
    assert claim["source_span"] == [100 + Linked.quote.index(ConditionalPorts.quote), 100 + len(Linked.quote)]


def test_a_model_that_finds_no_answer_is_told_apart_from_a_model_that_failed():
    class Abstaining(ConditionalPorts):
        def generate(self, *args):
            return "responded", {"status": "abstain", "evidence_ids": []}, None

    class Failing(ConditionalPorts):
        def generate(self, *args):
            return "unverified_transport", None, None

    abstained, failed = (Analysis(ports).analyze("회사", "2023-01-01", "실제로 인상됐나요?") for ports in (Abstaining(), Failing()))
    assert abstained["coverage"]["qwen"]["status"] == "abstained" and "selected" not in abstained
    assert abstained["warnings"] == ["Qwen은 전달받은 원문에 이 질문의 답이 없다고 판단했습니다. 아래에는 질문과 가까운 원문과 관계만 표시합니다. "
                                     "그중에는 Qwen이 받지 않은 원문도 있을 수 있습니다."]
    assert failed["warnings"] == ["Qwen의 답을 받지 못했거나 확인하지 못했습니다. 질문과 가까운 원문과 관계만 표시합니다."]
    assert abstained["cards"] and failed["cards"]


class ManyPorts(Ports):
    """Four sources; only the first is on a graph path. No model has a key."""
    quotes = ("조건이 성립하면 의무가 생깁니다.", "전환가액은 57,200원입니다.", "전환사채의 납입일은 2023-02-01입니다.", "이사회는 전환을 논의했습니다.")

    def evidence(self):
        linked, = super().evidence()
        return [replace(linked, evidence_id=f"e{number}", quote=quote) for number, quote in enumerate(self.quotes, 1)]

    def search(self, company, question, allowed):
        return ["e1", "e2", "e3", "e4"], ["minsync-bm25"], False


def test_without_a_model_the_passages_closest_to_the_question_are_shown():
    result = Analysis(ManyPorts()).analyze("회사", "2023-01-01", "전환사채의 전환가액은 얼마인가요?")
    assert "selected" not in result and result["coverage"]["qwen"]["status"] == "unverified_missing_key"
    assert [quote["evidence_id"] for quote in result["closest"]] == ["e2", "e3", "e4"]
    assert [quote["later_days"] for quote in result["closest"]] == [[], ["2023-02-01"], []]


def unavailable(*_):
    raise AnalysisUnavailable


@pytest.mark.parametrize(("port", "reply"), [("search", unavailable), ("paths", unavailable), ("paths", lambda *_: [])])
def test_the_closest_passages_stay_when_the_search_or_the_graph_gives_nothing(port, reply):
    ports = ManyPorts()
    setattr(ports, port, reply)
    result = Analysis(ports).analyze("회사", "2023-01-01", "전환사채의 전환가액은 얼마인가요?")
    assert result["cards"] == [] and result["closest"][0]["quote"] == "전환가액은 57,200원입니다."


def test_nothing_is_quoted_when_the_two_databases_disagree():
    def mismatch(*_):
        raise GraphLineageMismatch

    ports = ManyPorts()
    ports.paths = mismatch
    assert "closest" not in Analysis(ports).analyze("회사", "2023-01-01", "전환가액은?")


def test_a_citation_says_where_each_table_row_begins():
    item = laid_out(["머리 값"], ["이자율 1.0"], "이어지는 글", start=100)
    assert item.quote == "머리 값 이자율 1.0 이어지는 글"
    assert [item.quote[start:] for start in item.citation()["line_starts"]] == ["이자율 1.0 이어지는 글", "이어지는 글"]
    assert "line_starts" not in replace(item, rows=()).citation()
    assert set(item.citation()) - set(item.source()) == {"quote", "line_starts"}


def test_a_citation_names_the_columns_that_stand_above_the_quoted_rows():
    names = ("계약 상대방", "대출금액")
    table = laid_out(["연번 계약 상대방 대출금액"], ["1 농협은행 5,000", names], ["2 대구은행 7,000", names], ["합계(대출금액) 12,000"], start=100)
    lower = replace(table, quote="2 대구은행 7,000 합계(대출금액) 12,000", original_start=table.rows[2].start)
    assert lower.citation()["names_above"] == ["계약 상대방", "대출금액"]  # the total says one of them, but not above the value
    assert "names_above" not in table.citation()  # the quote has its header row


def test_a_token_count_the_provider_left_out_is_missing_and_not_zero():
    assert call_tokens({"prompt_tokens": 530}, "prompt_tokens", "completion_tokens") == {"input_tokens": 530}
    assert call_tokens({"prompt_tokens": "530", "completion_tokens": 0}, "prompt_tokens", "completion_tokens") == {"output_tokens": 0}
    assert call_tokens(None, "input_tokens", "output_tokens") == {}
