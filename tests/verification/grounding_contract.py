"""Independent oracle for the DART OpenAI-to-Qwen grounding gate."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
CUTOFF = "2023-08-18"
DOCUMENT_ID = "YP-DART-20230818000424"


@dataclass(frozen=True)
class SourceRange:
    capture: int
    sha256: str
    start: str
    exclusive_end: str


SOURCE_RULES = {
    f"{DOCUMENT_ID}-COVER": SourceRange(
        1, "93ea34aad5af4e8d1d3139002426c48125c1acc1ff0531b7aa45acbe0bcf87f8",
        "보고자 : 주식회사 대양금속", "보고구분 변경",
    ),
    f"{DOCUMENT_ID}-PLEDGE": SourceRange(
        2, "f8b33a17d3d2be1160cd9cd1de3ecf111c8461e7f260480ecb8c1ca7537f7ab5",
        "2. 보유주식등에 관한 계약", "다. 주요계약이 담보계약인 경우 추가 기재사항",
    ),
}


def source_ranges():
    excerpts = {}
    for evidence_id, rule in SOURCE_RULES.items():
        path = ROOT / f"corpus/dev03/{DOCUMENT_ID}-{rule.capture}.html"
        payload = path.read_bytes()
        assert sha256(payload).hexdigest() == rule.sha256, f"DART capture changed for {evidence_id}"
        text = " ".join(BeautifulSoup(payload, "html.parser").get_text(" ", strip=True).split())
        start = text.index(rule.start)
        end = text.index(rule.exclusive_end, start + len(rule.start))
        excerpts[evidence_id] = text[start:end].rstrip()
    return excerpts


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def assert_prepublication(result):
    check(result.get("company") == "영풍제지" and result.get("cutoff") == "2023-08-17", "unexpected control case")
    check(result.get("cards") == [], "analysis exposed cards before the source was public")
    for provider in ("openai", "qwen"):
        stage = result.get("coverage", {}).get(provider, {})
        check(stage.get("status") in (None, "not_run") and not stage.get("call"), f"{provider} was invoked before cutoff")


def assert_document_prepublication(result):
    check(result.get("company") == "영풍제지" and result.get("cutoff") == "2023-08-17", "unexpected control case")
    # The broad corpus may produce cards and model calls about other earlier documents.
    output = json.dumps(result, ensure_ascii=False)
    check("20230818000424" not in output, "a post-cutoff DART document or its lineage leaked")


def assert_etl_span(selection, source, stored=()):
    """`stored` is the evidence of the active ETL: a quote may run into the slices next to `source`, not past a gap."""
    check(source.published_at <= CUTOFF, "ETL source was published after cutoff")
    check(selection.get("source_sha256") == source.original_sha256, "ETL source SHA mismatch")
    span = selection.get("source_span")
    check(isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span),
          "ETL source offsets are missing or invalid")
    start, end = span
    check(start < end and start < source.original_end and source.original_start < end, "ETL source offsets miss the original span")
    same_page = [other for other in stored if (other.original_sha256, other.source_page) == (source.original_sha256, source.source_page)]
    page = {place: letter for piece in (source, *same_page) for place, letter in enumerate(piece.quote, piece.original_start)}
    quoted = "".join(page.get(place, " ") for place in range(start, end))  # the one space at a cut is not stored
    check(selection["quote"] == quoted and "  " not in quoted, "ETL source offsets do not reproduce the selected quote")


def accepted_openai_spans(result, originals, etl_sources=None):
    check(result.get("company") == "영풍제지" and result.get("cutoff") == CUTOFF, "unexpected DART case or cutoff")
    coverage = result.get("coverage", {})
    openai = coverage.get("openai", {})
    check(openai.get("status") == "verified", "OpenAI verified stage is missing")
    selected = openai.get("verified_evidence")
    check(isinstance(selected, list) and bool(selected), "OpenAI selected no auditable source span")
    accepted = {}
    for item in selected:
        evidence_id, quote = item.get("evidence_id"), item.get("quote")
        original_id = evidence_id
        if isinstance(evidence_id, str) and evidence_id.startswith("DART-20230818000424-"):
            original_id = "YP-" + evidence_id
        check(isinstance(evidence_id, str) and isinstance(quote, str) and len(quote.strip()) >= 12,
              "OpenAI evidence ID or quote is invalid")
        if etl_sources is not None:
            check(evidence_id in etl_sources, "OpenAI selection is missing from the active ETL")
            assert_etl_span(item, etl_sources[evidence_id], etl_sources.values())
        if original_id in originals:
            check(quote in originals[original_id], "OpenAI quote is not contiguous under its original source ID")
        else:
            check(etl_sources is not None, "OpenAI evidence ID is outside the fixed DART sources")
        accepted.setdefault(evidence_id, []).append(quote)
    return accepted


def assert_grounded(result, originals, etl_sources=None):
    accepted = accepted_openai_spans(result, originals, etl_sources)
    qwen = result.get("coverage", {}).get("qwen", {})
    check(qwen.get("status") == "verified", "Qwen verified stage is missing")
    claims = [*result.get("selected", []), *(claim for card in result.get("cards", []) for claim in card.get("generated_claims", []))]
    check(bool(claims), "Qwen returned no visible verified claim")
    for shown in (*result.get("selected", []), *result.get("closest", [])) if etl_sources is not None else ():
        check(shown.get("evidence_id") in etl_sources, "a shown quote is missing from the active ETL")
        assert_etl_span(shown, etl_sources[shown["evidence_id"]], etl_sources.values())
    evidence = qwen.get("verified_excerpt")
    if evidence is not None:
        claims.append(evidence)
    for claim in claims:
        evidence_id, quote = claim.get("evidence_id"), claim.get("quote")
        check(isinstance(quote, str) and len(quote.strip()) >= 12, "Qwen returned an invalid quote")
        check(any(quote in span for span in accepted.get(evidence_id, [])),
              "Qwen quote is outside the OpenAI-selected span for its evidence ID")
