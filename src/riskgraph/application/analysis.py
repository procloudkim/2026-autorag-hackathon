"""Coordinate point-in-time retrieval, graph evidence and extractive generation."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
import re
from time import monotonic
from typing import Mapping, Protocol
from uuid import uuid4

from riskgraph.application.fact_lookup import pledged_total
from riskgraph.domain.table_facts import mentions_person


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    document_id: str
    title: str
    published_at: str
    source_url: str
    location: str
    quote: str
    entities: Mapping[str, str]
    stance: str
    original_sha256: str | None = None
    original_start: int | None = None
    original_end: int | None = None
    relations: tuple[tuple[str, str, str], ...] = ()
    source_page: int | None = None
    segment_id: str | None = None

    def citation(self) -> dict:
        citation = {
            "evidence_id": self.evidence_id, "document_id": self.document_id,
            "title": self.title, "published_at": self.published_at,
            "source_url": self.source_url, "location": self.location, "quote": self.quote,
        }
        if self.source_page is not None:
            citation["page"] = self.source_page
        if self.original_sha256:
            citation["source_sha256"] = self.original_sha256
        if self.original_start is not None and self.original_end is not None:
            citation["source_span"] = [self.original_start, self.original_end]
        return citation


class AnalysisUnavailable(Exception):
    """An external boundary could not supply usable data."""


class ETLNotReady(AnalysisUnavailable):
    """No consistent active acquisition, warehouse and graph snapshot."""


class GraphLineageMismatch(AnalysisUnavailable):
    """Neo4j and the ETL warehouse disagree about a returned edge."""


class AnalysisPorts(Protocol):
    def evidence(self) -> list[Evidence]: ...
    def etl(self) -> dict: ...
    def catalog(self, company: str, day: str) -> list[dict]: ...
    def standing_facts(self, **scope: str | None) -> list[dict]: ...
    def search(self, company: str, question: str, allowed: Mapping[str, Evidence]) -> tuple[list[str], list[str], bool]: ...
    def paths(self, company: str, cutoff: str, allowed: Mapping[str, Evidence], seeds: list[str]) -> list[dict]: ...
    def extract(self, evidence: list[Evidence]) -> tuple[str, dict | None, dict | None]: ...
    def generate(self, company: str, cutoff: str, question: str, evidence: list[Evidence]) -> tuple[str, dict | None, dict | None]: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def call_timing(started_at: str, start: float) -> dict:
    return {"started_at": started_at, "elapsed_ms": round((monotonic() - start) * 1000)}


class Analysis:
    def __init__(self, ports: AnalysisPorts):
        self.ports = ports

    def analyze(self, company: str, cutoff: str, question: str) -> dict:
        cutoff_day = date.fromisoformat(cutoff)
        if cutoff_day.isoformat() != cutoff or not company.strip() or not question.strip():
            raise ValueError("invalid analysis input")
        company = company.strip()
        question = question.strip()
        warnings = []
        coverage = {name: {"status": "not_run"} for name in ("etl", "evidence", "autorag", "graph", "openai", "qwen")}
        coverage["autorag"].update({"call": None, "retrieved_sources": []})
        coverage["openai"].update({"call": None, "verified_evidence": []})
        coverage["qwen"]["call"] = None
        result = {
            "company": company, "cutoff": cutoff, "cards": [], "coverage": coverage, "warnings": warnings,
            "execution": {
                "id": str(uuid4()), "started_at": utc_now(),
                "cpu_embedding": {"status": "not_used", "scope": "analysis_request"},
            },
        }
        try:
            library = self.ports.evidence()
            coverage["etl"] = self.ports.etl()
        except ETLNotReady:
            coverage["etl"]["status"] = "not_ready"
            warnings.append("활성 ETL 스냅샷이 준비되지 않았습니다. 공시 적재 후 다시 확인하세요.")
            return result
        except AnalysisUnavailable:
            coverage["evidence"]["status"] = "unavailable"
            warnings.append("검증된 원문 발췌를 읽을 수 없어 판단을 유보합니다.")
            return result

        eligible_documents = {
            item.document_id for item in library
            if item.published_at <= cutoff and company in item.entities.values()
        }
        eligible = {
            item.evidence_id: item for item in library
            if item.published_at <= cutoff and item.document_id in eligible_documents
        }
        allowed = {eid: item for eid, item in eligible.items() if item.quote}
        coverage["evidence"] = {
            "status": "ok" if allowed else ("unavailable" if eligible else "no_evidence"),
            "eligible": len(eligible), "available": len(allowed),
            "candidate_document_ids": sorted(eligible_documents),
            "candidate_document_count": len(eligible_documents),
        }
        # Read before the search: a stored total does not depend on the search server, the graph or a model.
        largest_holders = {(item.document_id, holder) for item in allowed.values() for owner, kind, holder in item.relations
                           if (owner, kind) == (company, "HAS_MAJOR_SHAREHOLDER")}
        try:
            result["pledged_total"] = pledged_total(self.ports.catalog, self.ports.standing_facts, company, question, cutoff,
                                                    {item.document_id for item in allowed.values()}, largest_holders)
        except AnalysisUnavailable:
            result["pledged_total"] = {"status": "not_connected"}
        if len(allowed) < len(eligible):
            warnings.append("일부 적격 원문 발췌를 확인할 수 없어 인용에서 제외했습니다.")
        if not allowed:
            warnings.append("선택한 기업과 기준일에 적격 원문 근거가 없어 판단을 유보합니다.")
            return result

        started_at, started = utc_now(), monotonic()
        try:
            seeds, methods, stale = self.ports.search(company, question, allowed)
        except AnalysisUnavailable:
            coverage["autorag"].update({"status": "unavailable", "call": call_timing(started_at, started)})
            warnings.append("AutoRAG 응답을 확인하지 못해 판단을 유보합니다.")
            return result
        seeds = list(dict.fromkeys(eid for eid in seeds if eid in allowed))
        coverage["autorag"] = {
            "status": "ok" if seeds else "no_evidence", "evidence_ids": seeds,
            "methods": methods, "stale": stale, "call": call_timing(started_at, started),
            "retrieved_sources": [
                {key: value for key, value in allowed[eid].citation().items() if key != "quote"}
                for eid in seeds
            ],
        }
        if stale:
            warnings.append("AutoRAG 인덱스 갱신이 필요합니다. 원문 발췌와 기준일을 확인한 근거만 표시합니다.")
        if not seeds:
            warnings.append("검색에서 적격 근거를 찾지 못해 판단을 유보합니다.")
            return result

        try:
            paths = self.ports.paths(company, cutoff, allowed, seeds)
        except GraphLineageMismatch:
            coverage["graph"]["status"] = "inconsistent_lineage"
            warnings.append("그래프와 ETL 창고의 원천 기록이 일치하지 않아 판단을 유보합니다.")
            return result
        except AnalysisUnavailable:
            coverage["graph"]["status"] = "unavailable"
            warnings.append("Neo4j에서 관계 경로를 확인하지 못해 판단을 유보합니다.")
            return result
        paths = [
            path for path in paths
            if len(path["entities"]) == 3 and path["entities"][0] == company
            and len(path["relations"]) == 2 and len(path["evidence_ids"]) == 2
            and all(eid in allowed for eid in path["evidence_ids"])
            and any(eid in seeds for eid in path["evidence_ids"])
        ]
        paths = [{**path, "path_kind": path_kind(path)} for path in paths]
        paths.sort(key=lambda path: path["path_kind"] == "provenance")
        coverage["graph"] = {"status": "ok" if paths else "no_path", "paths": paths}
        if not paths:
            warnings.append("적격 근거로 연결되는 두 단계 관계가 없어 판단을 유보합니다.")
            return result

        used = {}
        for path in paths:
            provenance = path["path_kind"] == "provenance"
            evidence = [allowed[eid] for eid in dict.fromkeys(path["evidence_ids"])]
            mitigations = [
                item for item in allowed.values()
                if not provenance and item.stance == "mitigation"
                and set(item.entities.values()).intersection(path["entities"])
            ]
            used.update((item.evidence_id, item) for item in evidence + mitigations)
            result["cards"].append({
                "title": " → ".join(path["entities"]),
                "path_kind": path["path_kind"],
                "status": "source_provenance" if provenance else "supported_relationship",
                "summary": (
                    "기업, 공시와 원문 구간 연결을 확인했습니다." if provenance
                    else "공개 근거로 관계 경로를 확인했습니다."
                ),
                "graph_path": path,
                "citations": [item.citation() for item in evidence],
                "mitigations": [item.citation() for item in mitigations],
                "uncertainty": (
                    "이 경로는 원문의 출처이며 위험 발생 여부는 판단하지 않습니다." if provenance
                    else "조건의 실제 발생 여부와 최종 재무 영향은 이 관계만으로 확정할 수 없습니다."
                ),
                **({} if provenance else conditional_details(evidence)),
            })

        risk_ids = {eid for path in paths if path["path_kind"] == "risk" for eid in path["evidence_ids"]}
        offered = offered_segments(list(used.values()), question, risk_ids)
        if not offered:
            coverage["openai"]["status"] = "no_eligible_excerpts"
            coverage["qwen"]["status"] = "not_run_no_verified_selection"
            warnings.append("검증된 원문 카드만 표시합니다. 추출할 수 있는 발췌가 없습니다.")
            return result
        extraction_status, selection, extraction_call = self.ports.extract(list(offered.values()))
        selection_coverage = coverage["openai"]
        selection_coverage["call"] = extraction_call
        selections, rejected = verified_selections(selection, offered) if extraction_status == "responded" else ({}, 0)
        selection_coverage["rejected_count"] = rejected
        selection_coverage["status"] = (
            ("verified" if selections else "unverified_output") if extraction_status == "responded" else extraction_status
        )
        selection_coverage["candidate_span_count"] = len(offered)
        for item in selections.values():
            location = item.citation()
            location["segment_id"] = item.segment_id
            selection_coverage["verified_evidence"].append(location)
        coverage["graph"]["verified_claims"] = [
            {**edge, "path_kind": path["path_kind"], "verified_quote": selections[edge["evidence_id"]].quote}
            for path in paths for edge in path.get("lineage", []) if edge["evidence_id"] in selections
        ]
        if not selections:
            coverage["qwen"]["status"] = "not_run_no_verified_selection"
            warnings.append("OpenAI 선택 인용을 확인하지 못해 Qwen 생성을 유보합니다. 원문과 관계 경로를 표시합니다.")
            return result

        qwen_status, answer, qwen_call = self.ports.generate(company, cutoff, question, list(selections.values()))
        coverage["qwen"]["call"] = qwen_call
        if qwen_status == "responded":
            if answer in ({"status": "abstain", "claims": []}, {"status": "abstain", "evidence_ids": []}):
                qwen_status = "abstained"
            else:
                claims = verified_claims(answer, selections)
                qwen_status = "verified" if claims else "unverified_output"
                if claims:
                    coverage["qwen"]["selection_mode"] = "evidence_ids" if "evidence_ids" in answer else "quotes"
                    coverage["qwen"]["verified_excerpt"] = next(
                        (claim for claim in claims if len(claim["quote"]) <= 320), None
                    )
                    for card in result["cards"]:
                        linked = {item["evidence_id"] for item in card["citations"] + card["mitigations"]}
                        card["generated_claims"] = [claim for claim in claims if claim["evidence_id"] in linked]
        coverage["qwen"]["status"] = qwen_status
        if qwen_status == "unverified_missing_key":
            warnings.append("Qwen 키가 등록되지 않아 생성 응답은 미검증입니다. 원문과 관계 경로를 표시합니다.")
        elif qwen_status != "verified":
            warnings.append("Qwen에서 인용을 검증한 답변을 확보하지 못했습니다. 원문과 관계 경로를 표시합니다.")
        return result


def path_kind(path: dict) -> str:
    provenance_relations = {"FILED_DISCLOSURE", "HAS_SOURCE_SECTION"}
    return "provenance" if provenance_relations.intersection(path["relations"]) else "risk"


def evidence_sentences(quote: str) -> list[str]:
    return re.split(r"(?<=[.?!])\s+", quote)


def conditional_details(evidence: list[Evidence]) -> dict:
    for item in evidence:
        for sentence in evidence_sentences(item.quote):
            condition = re.fullmatch(
                r"(.+?경우(?:\([^)]*\))?)[,，]?\s+(.+(?:상향|하향|상환부담|상환 부담|부담이).*)",
                sentence,
            )
            if condition:
                return {
                    "risk_trigger": condition[1],
                    "potential_impact": condition[2],
                    "conditional_evidence_id": item.evidence_id,
                }
    return {}


SLICE = 900  # db/scripts/filing_catalog.py stores a DART section in slices of this length


def cut_ends(item: Evidence) -> tuple[bool, bool]:
    """Whether the section goes on before and after a stored slice, whose id ends with its offset."""
    offset = re.search(r"-e\d+-[0-9a-f]{12}-(\d+)$", item.evidence_id)
    if not offset:
        return False, False
    return offset[1] != "0", (item.original_end or 0) >= int(offset[1]) + SLICE - 1  # a space at the cut is not stored


def offered_segments(evidence: list[Evidence], question: str, risk_ids: set[str]) -> dict[str, Evidence]:
    terms = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", question.casefold()))
    fragments = {term[i:i + 3] for term in terms if len(term) >= 4 for i in range(len(term) - 2)}

    def rank(text: str) -> tuple[int, int]:
        text = re.sub(r"\s+", "", text.casefold())
        return sum(term in text for term in terms), sum(fragment in text for fragment in fragments)

    def span_rank(span: Evidence) -> tuple[int, int]:
        words, partial = rank(span.quote)
        aggregate = "합계" in span.quote and any(term in question for term in ("담보", "지분", "합계", "주식 수"))
        return words + 2 * aggregate, partial

    candidates = []
    witnessed = set()
    for item in sorted(evidence, key=lambda source: source.evidence_id not in risk_ids):
        boundary = r"(?<=[.?!])\s+(?!예정)|\s+(?=(?:합계\s*\((?!비율)|\d{1,2} (?:주식회사|㈜|\(주\))))"
        boundaries = list(re.finditer(boundary, item.quote))
        starts = [0, *(match.end() for match in boundaries)]
        ends = [*(match.start() for match in boundaries), len(item.quote)]
        spans = []
        cut_before, cut_after = cut_ends(item)
        for begin, end in zip(starts, ends, strict=True):
            quote = item.quote[begin:end]
            if not 12 <= len(quote) <= 500 or mentions_person(quote):
                continue
            if begin == 0 and cut_before or end == len(item.quote) and cut_after and quote[-1] not in ".?!":
                continue  # half a sentence may have lost its condition
            source_start = item.original_start + begin if item.original_start is not None else None
            source_end = item.original_start + end if item.original_start is not None else None
            identity = (item.original_sha256, item.source_page, source_start, source_end)
            if item.original_sha256 and source_start is not None:
                if identity in witnessed:
                    continue
                witnessed.add(identity)
            segment_id = f"{item.evidence_id}:{begin}:{end}"
            spans.append(replace(item, quote=quote, original_start=source_start,
                                 original_end=source_end, segment_id=segment_id))
        spans.sort(key=span_rank, reverse=True)
        if spans:
            words, partial = rank(item.title + " " + item.location + " " + item.quote)
            risk = item.evidence_id in risk_ids
            candidates.append(((words + risk, risk, partial), spans[:3]))

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    top_sources = [spans for _, spans in candidates[:4]]
    ordered = [spans[depth] for depth in range(3) for spans in top_sources if len(spans) > depth]
    offered = {}
    remaining = 2400
    for span in ordered[:10]:
        if len(span.quote) <= remaining:
            offered[span.segment_id] = span
            remaining -= len(span.quote)
    return offered


def verified_selections(answer: dict | None, offered: Mapping[str, Evidence]) -> tuple[dict[str, Evidence], int]:
    if not isinstance(answer, dict):
        return {}, 0
    selected = {}
    if set(answer) == {"span_ids"} and isinstance(answer["span_ids"], list):
        for segment_id in answer["span_ids"]:
            span = offered.get(segment_id) if isinstance(segment_id, str) else None
            if span:
                selected.setdefault(span.evidence_id, span)
        return selected, len(answer["span_ids"]) - len(selected)

    if set(answer) != {"claims"} or not isinstance(answer["claims"], list):
        return {}, 0
    # Compatibility for ports that return literal citations, bounded to the same offered spans.
    for claim in answer["claims"]:
        if not isinstance(claim, dict) or set(claim) != {"evidence_id", "quote"}:
            continue
        eid, quote = claim["evidence_id"], claim["quote"]
        if not isinstance(eid, str) or not isinstance(quote, str) or len(quote.strip()) < 12 or eid in selected:
            continue
        for span in offered.values():
            if span.evidence_id == eid and quote == span.quote:  # a shorter quote may have lost its condition
                selected[eid] = span
                break
    return selected, len(answer["claims"]) - len(selected)


def verified_claims(answer: dict | None, evidence: Mapping[str, Evidence]) -> list[dict]:
    if not isinstance(answer, dict) or answer.get("status") != "supported":
        return []
    if set(answer) == {"status", "evidence_ids"}:
        ids = answer["evidence_ids"]
        if (
            not isinstance(ids, list) or not 1 <= len(ids) <= 4
            or any(not isinstance(eid, str) or eid not in evidence for eid in ids)
        ):
            return []
        return [{"evidence_id": eid, "quote": evidence[eid].quote} for eid in dict.fromkeys(ids)]
    if set(answer) != {"status", "claims"}:
        return []
    claims = answer["claims"]
    if not isinstance(claims, list) or not 1 <= len(claims) <= 4:
        return []
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"evidence_id", "quote"}:
            return []
        eid, quote = claim["evidence_id"], claim["quote"]
        if not isinstance(eid, str) or not isinstance(quote, str) or len(quote.strip()) < 12:
            return []
        if eid not in evidence:
            return []
        if quote != evidence[eid].quote:  # a shorter quote may have lost its condition
            return []
    return claims


def analyze(company: str, cutoff: str, question: str) -> dict:
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    return Analysis(LocalAnalysisPorts()).analyze(company, cutoff, question)
