"""Coordinate point-in-time retrieval, graph evidence and extractive generation."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from time import monotonic
from typing import Mapping, Protocol
from uuid import uuid4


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

    def citation(self) -> dict:
        return {
            "evidence_id": self.evidence_id, "document_id": self.document_id,
            "title": self.title, "published_at": self.published_at,
            "source_url": self.source_url, "location": self.location, "quote": self.quote,
        }


class AnalysisUnavailable(Exception):
    """An external boundary could not supply usable data."""


class AnalysisPorts(Protocol):
    def evidence(self) -> list[Evidence]: ...
    def search(self, company: str, question: str, allowed: Mapping[str, Evidence]) -> tuple[list[str], list[str], bool]: ...
    def paths(self, company: str, cutoff: str, allowed: Mapping[str, Evidence], seeds: list[str]) -> list[dict]: ...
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
        coverage = {name: {"status": "not_run"} for name in ("evidence", "autorag", "graph", "qwen")}
        coverage["autorag"].update({"call": None, "retrieved_sources": []})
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
        }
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
        coverage["graph"] = {"status": "ok" if paths else "no_path", "paths": paths}
        if not paths:
            warnings.append("적격 근거로 연결되는 두 단계 관계가 없어 판단을 유보합니다.")
            return result

        used = {}
        for path in paths:
            evidence = [allowed[eid] for eid in dict.fromkeys(path["evidence_ids"])]
            mitigations = [
                item for item in allowed.values()
                if item.stance == "mitigation"
                and set(item.entities.values()).intersection(path["entities"])
            ]
            used.update((item.evidence_id, item) for item in evidence + mitigations)
            result["cards"].append({
                "title": " → ".join(path["entities"]),
                "status": "supported_relationship",
                "summary": "공개 근거로 관계 경로를 확인했습니다.",
                "graph_path": path,
                "citations": [item.citation() for item in evidence],
                "mitigations": [item.citation() for item in mitigations],
                "uncertainty": "조건의 실제 발생 여부와 최종 재무 영향은 이 관계만으로 확정할 수 없습니다.",
                **conditional_details(evidence),
            })

        qwen_status, answer, qwen_call = self.ports.generate(company, cutoff, question, list(used.values()))
        coverage["qwen"]["call"] = qwen_call
        if qwen_status == "responded":
            if answer == {"status": "abstain", "claims": []}:
                qwen_status = "abstained"
            else:
                claims = verified_claims(answer, used)
                qwen_status = "verified" if claims else "unverified_output"
                if claims:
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


def verified_claims(answer: dict | None, evidence: Mapping[str, Evidence]) -> list[dict]:
    if not isinstance(answer, dict) or set(answer) != {"status", "claims"} or answer["status"] != "supported":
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
        excerpt = evidence[eid].quote
        if quote != excerpt and quote not in evidence_sentences(excerpt):
            return []
    return claims


def analyze(company: str, cutoff: str, question: str) -> dict:
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    return Analysis(LocalAnalysisPorts()).analyze(company, cutoff, question)
