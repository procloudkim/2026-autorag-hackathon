"""Run retrieval comparisons without exposing the reference answers to a retriever."""

import json
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from math import isfinite
from time import perf_counter
from typing import Protocol

from riskgraph.application.analysis import Evidence
from riskgraph.application.workspace import eligible_evidence
from riskgraph.domain.risk_paths import (
    MAX_CANDIDATES,
    SEED_COUNT,
    TOP_K,
    RiskPath,
    expand,
    pledge_contract,
)

ARMS = ("B0", "B1", "B2", "E1", "E2")


@dataclass(frozen=True)
class CandidatePool:
    spans: dict[str, Evidence]

    @property
    def texts(self) -> dict[str, str]:
        return {key: span.quote for key, span in self.spans.items()}

    @property
    def digest(self) -> str:
        manifest = "".join(f"{key} {sha256(text.encode()).hexdigest()}\n" for key, text in self.texts.items())
        return sha256(manifest.encode()).hexdigest()


def candidate_pool(library: list[Evidence], company: str, cutoff: str) -> CandidatePool:
    if not company.strip() or date.fromisoformat(cutoff).isoformat() != cutoff:
        raise ValueError("invalid company or cutoff")
    if len({span.evidence_id for span in library}) != len(library):
        raise ValueError("duplicate evidence ID")
    if any(date.fromisoformat(span.published_at).isoformat() != span.published_at for span in library):
        raise ValueError("invalid publication date")
    _, eligible = eligible_evidence(library, company, cutoff)
    if len(eligible) > MAX_CANDIDATES or any(not span.quote.strip() for span in eligible.values()):
        raise ValueError("unverified source or candidate budget exceeded")
    ordered = sorted(eligible.values(), key=lambda span: sha256(span.evidence_id.encode()).digest())
    return CandidatePool({f"p{i:03d}": span for i, span in enumerate(ordered, 1)})


class Search(Protocol):
    def keyword(self, question: str, pool: CandidatePool) -> list[dict]: ...
    def vector(self, question: str, pool: CandidatePool) -> list[dict]: ...
    def hybrid(self, question: str, pool: CandidatePool) -> list[dict]: ...


class Graph(Protocol):
    def paths(self, company: str, cutoff: str, allowed: dict[str, Evidence], seeds: list[str]) -> list[RiskPath]: ...
    def dated(self, paths: list[RiskPath], cutoff: str, allowed: dict[str, Evidence]) -> list[RiskPath]: ...


def unmeasured(reason: str) -> dict:
    return {"status": "unmeasured", "ranked": None, "reason": reason}


def source_ref(span: Evidence) -> dict:
    return {
        "document_id": span.document_id, "published_at": span.published_at, "stance": span.stance,
        "source_sha256": span.original_sha256, "page": span.source_page, "location": span.location,
        "start": span.original_start, "end": span.original_end, "quote_sha256": sha256(span.quote.encode()).hexdigest(),
    }


def _rank(method, question: str, pool: CandidatePool, *, full: bool) -> dict:
    started = perf_counter()
    try:
        hits = method(question, pool)
        ids = [pool.spans[hit["id"]].evidence_id for hit in hits]
        if len(ids) != len(set(ids)) or (full and len(ids) != len(pool.spans)):
            raise ValueError("invalid ranked pool")
        if not all(isfinite(hit["score"]) for hit in hits):
            raise ValueError("nonfinite score")
        result = {"status": "ok", "hits": hits, "ranked": ids[:TOP_K]}
    except Exception as error:
        # A failed engine must keep its row, without storing private diagnostics.
        result = unmeasured(type(error).__name__)
    result["elapsed_ms"] = (perf_counter() - started) * 1000
    return result


def retrieve(library: list[Evidence], company: str, cutoff: str, question: str, search: Search, graph: Graph | None) -> dict:
    pool = candidate_pool(library, company, cutoff)
    eligible = {key: span.evidence_id for key, span in pool.spans.items()}
    scope = [company, cutoff, eligible, [source_ref(s) for s in pool.spans.values()]]
    arms: dict[str, dict] = {}
    report: dict = {
        "company": company, "as_of": cutoff, "digest": pool.digest, "eligible": eligible,
        "scope_sha256": sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest(),
        "arms": arms, "seeds": [], "paths": None,
        "calls": {"keyword": 0, "vector": 0, "hybrid": 0, "graph": 0},
    }
    if not eligible:
        report["arms"] = {arm: {"status": "no_evidence", "ranked": [], "elapsed_ms": None} for arm in ARMS}
        report["paths"] = []
        return report
    baselines = (("B0", "keyword", search.keyword), ("B1", "vector", search.vector), ("B2", "hybrid", search.hybrid))
    for arm, name, method in baselines:
        report["calls"][name] += 1
        arms[arm] = _rank(method, question, pool, full=arm != "B0")
    _expand_graph(report, pool, graph)
    return report


def _expand_graph(report: dict, pool: CandidatePool, graph: Graph | None) -> None:
    arms = report["arms"]
    hybrid_ms = arms["B2"]["elapsed_ms"]
    if arms["B2"]["status"] == "unmeasured":
        for arm in ("E1", "E2"):
            arms[arm] = dict(unmeasured("hybrid_unavailable"), elapsed_ms=hybrid_ms)
        return
    ordering = [report["eligible"][hit["id"]] for hit in arms["B2"]["hits"]]
    origin = sha256("\n".join(ordering).encode()).hexdigest()
    arms["B2"]["origin"] = origin
    report["seeds"] = ordering[:SEED_COUNT]
    allowed = {span.evidence_id: span for span in pool.spans.values()}
    started = perf_counter()
    try:
        if graph is None:
            raise ConnectionError
        report["calls"]["graph"] += 1
        paths = graph.paths(report["company"], report["as_of"], allowed, report["seeds"])
    except Exception as error:
        report["graph_ms"] = (perf_counter() - started) * 1000
        for arm in ("E1", "E2"):
            arms[arm] = dict(unmeasured(type(error).__name__), elapsed_ms=hybrid_ms + report["graph_ms"])
        return
    report["graph_ms"] = (perf_counter() - started) * 1000
    for arm in ("E1", "E2"):
        started = perf_counter()
        if arm == "E2" and paths:
            try:
                paths = graph.dated(paths, report["as_of"], allowed)
            except Exception as error:
                arms[arm] = dict(unmeasured(type(error).__name__), origin=origin,
                                 elapsed_ms=hybrid_ms + report["graph_ms"] + (perf_counter() - started) * 1000)
                break
        result = expand(ordering, paths, report["as_of"], temporal=arm == "E2")
        arms[arm] = {**result, "origin": origin, "status": "ok" if result["selected"] else "no_path"}
        arms[arm]["elapsed_ms"] = hybrid_ms + report["graph_ms"] + (perf_counter() - started) * 1000
    report["paths"] = [[asdict(step) for step in path] for path in paths]


def _loans(company: str, eligible: list[Evidence]):
    for loan in eligible:
        for event, kind, borrower in loan.relations:
            if kind == "NAMES_LOAN_BORROWER" and (company, "ANNOUNCED_LOAN_DECISION", event) in loan.relations:
                yield loan, event, borrower


def transaction_checks(company: str, eligible: list[Evidence]) -> list[dict]:
    """Inspect source joins after ranking. These checks never supply graph edges or additional hits."""
    checks: list[dict] = []
    for loan, event, borrower in _loans(company, eligible):
        for source in eligible:
            if (source.document_id != loan.document_id
                    and (company, "ANNOUNCED_DEBT_GUARANTEE", borrower) in source.relations):
                for party, role, creditor in source.relations:
                    if party == borrower and role == "NAMED_GUARANTEE_CREDITOR":
                        checks.append({"loan": loan.evidence_id, "guarantee": source.evidence_id,
                                       "borrower": borrower, "creditor": creditor})
            if source.document_id != loan.document_id or not any(
                start == event and kind == "DISCLOSES_NO_CONTROL_CHANGE_FOR_THIS_LOAN"
                for start, kind, _ in source.relations
            ):
                continue
            for report in eligible:
                if (borrower, "PLEDGES_SHARES", f"{company} 주식담보계약") not in report.relations:
                    continue
                row = pledge_contract(company, borrower, loan.quote, source.quote, report.quote)
                if row:
                    checks.append({"loan": loan.evidence_id, "collateral": source.evidence_id,
                                   "report": report.evidence_id, **row})
    return checks
