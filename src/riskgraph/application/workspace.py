"""Read-only research workspace views over the same point-in-time evidence as the analysis."""

from typing import Iterable, Mapping, Protocol, Sequence

from riskgraph.application.analysis import Evidence, path_kind
from riskgraph.domain.case_library import CASES, Case
from riskgraph.domain.disclosure_patterns import PATTERN_BY_CODE, PATTERNS, classify, screen, selected_patterns


PRICE_NOTICE = "검증된 시세 데이터는 아직 연동되지 않았습니다."
SCREEN_DISCLAIMER = "패턴 일치 수는 위법 가능성이나 투자 위험 확률을 뜻하지 않습니다. 공시 제목 기준의 결정론적 분류입니다."
CASE_NOTICE = "원문과 기준일을 검증한 세 사례만 싣습니다. 추가 후보는 검증 전이라 표시하지 않습니다."


class WorkspacePorts(Protocol):
    def evidence(self) -> list[Evidence]: ...
    def etl(self) -> dict: ...
    def issuers(self) -> Mapping[str, tuple[str, str]]: ...


def eligible_evidence(library: Iterable[Evidence], company: str, as_of: str) -> tuple[set[str], dict[str, Evidence]]:
    """Mirror of the eligibility rule in Analysis.analyze."""
    library = list(library)
    eligible_documents = {
        item.document_id for item in library
        if item.published_at <= as_of and company in item.entities.values()
    }
    eligible = {
        item.evidence_id: item for item in library
        if item.published_at <= as_of and item.document_id in eligible_documents
    }
    return eligible_documents, eligible


def company_documents(library: Sequence[Evidence], company: str, as_of: str) -> tuple[list[dict], dict[str, Evidence]]:
    """Eligible documents in publication order and the quoted evidence that may be shown."""
    _, eligible = eligible_evidence(library, company, as_of)
    shown = {evidence_id: item for evidence_id, item in eligible.items() if item.quote}
    documents = {}
    for item in sorted(eligible.values(), key=lambda source: (source.published_at, source.evidence_id)):
        document = documents.setdefault(item.document_id, {
            "document_id": item.document_id, "title": item.title, "published_at": item.published_at,
            "source_url": item.source_url, "evidence_ids": [],
        })
        if item.quote:
            document["evidence_ids"].append(item.evidence_id)
    ordered = sorted(documents.values(), key=lambda document: (document["published_at"], document["document_id"]))
    return ordered, shown


def pattern_labels(title: str) -> list[dict]:
    return [{"code": code, "label": PATTERN_BY_CODE[code].label} for code in classify(title)]


def shown_relations(shown: Mapping[str, Evidence]) -> list[dict]:
    relations = {}
    for item in shown.values():
        for origin, kind, target in item.relations:
            relations.setdefault((origin, kind, target, item.evidence_id), {
                "from": origin, "kind": kind, "to": target, "path_kind": path_kind({"relations": [kind]}),
                "stance": item.stance, "evidence_id": item.evidence_id, "document_id": item.document_id,
                "published_at": item.published_at,
            })
    return sorted(relations.values(), key=lambda edge: (
        edge["published_at"], edge["document_id"], edge["from"], edge["kind"], edge["to"], edge["evidence_id"]))


class Workspace:
    def __init__(self, ports: WorkspacePorts, cases: Sequence[Case] = CASES):
        self.ports = ports
        self.case_library = tuple(cases)

    def verified_library(self) -> tuple[list[Evidence], dict]:
        library = self.ports.evidence()
        return library, self.ports.etl()

    def companies(self) -> dict:
        _, etl = self.verified_library()
        issuers = self.ports.issuers()
        case_by_company = {case.company: case for case in self.case_library}
        case_names = [case.company for case in self.case_library if case.company in issuers]
        names = case_names + sorted(name for name in issuers if name not in case_names)
        companies = []
        for name in names:
            dart_corp_code, default_as_of = issuers[name]
            case = case_by_company.get(name)
            companies.append({
                "name": name, "dart_corp_code": dart_corp_code, "stock_code": case.stock_code if case else None,
                "default_as_of": default_as_of, "default_question": case.question if case else None,
                "case_id": case.case_id if case else None,
            })
        return {"snapshot": dict(etl), "companies": companies}

    def company_view(self, company: str, as_of: str) -> dict:
        library, etl = self.verified_library()
        documents, shown = company_documents(library, company, as_of)
        relations = shown_relations(shown)
        return {
            "company": company, "as_of": as_of, "snapshot": snapshot_identity(etl),
            "coverage": {
                "status": "ok" if shown else "no_evidence", "document_count": len(documents),
                "evidence_count": len(shown), "relation_count": len(relations),
                "risk_relation_count": sum(edge["path_kind"] == "risk" for edge in relations),
            },
            "documents": [{**document, "patterns": pattern_labels(document["title"])} for document in documents],
            "relations": relations,
            "evidence": {evidence_id: {**item.citation(), "stance": item.stance}
                         for evidence_id, item in sorted(shown.items())},
            "notices": [PRICE_NOTICE],
        }

    def screener(self, as_of: str, conditions: Sequence[str] | None, min_matches: int) -> dict:
        selected = selected_patterns(conditions or [pattern.code for pattern in PATTERNS])
        library, etl = self.verified_library()
        issuers = self.ports.issuers()
        documents_by_company = {}
        for company in issuers:
            documents, _ = company_documents(library, company, as_of)
            documents_by_company[company] = [
                {key: document[key] for key in ("document_id", "title", "published_at", "source_url")}
                for document in documents
            ]
        published = {item.document_id: item.published_at for item in library if item.published_at <= as_of}
        return {
            "as_of": as_of, "snapshot": snapshot_identity(etl),
            "universe": {
                "company_count": len(issuers), "document_count": len(published),
                "first_published_at": min(published.values(), default=None),
                "last_published_at": max(published.values(), default=None),
            },
            "patterns": [{"code": pattern.code, "label": pattern.label, "description": pattern.description}
                         for pattern in PATTERNS],
            "selected": list(selected), "min_matches": min_matches,
            "rows": [{"company": row["company"], "dart_corp_code": issuers[row["company"]][0],
                      **{key: row[key] for key in ("matched_count", "latest_matched_at", "document_count", "matched")}}
                     for row in screen(documents_by_company, selected, min_matches)],
            "insufficient": [{"company": company, "dart_corp_code": issuers[company][0], "reason": "no_documents"}
                             for company in sorted(issuers) if not documents_by_company[company]],
            "disclaimer": SCREEN_DISCLAIMER,
        }

    def cases(self) -> dict:
        library, _ = self.verified_library()
        cases = []
        for case in self.case_library:
            documents, _ = company_documents(library, case.company, case.benchmark_as_of)
            counts = {}
            for document in documents:
                for code in classify(document["title"]):
                    counts[code] = counts.get(code, 0) + 1
            cases.append({
                "case_id": case.case_id, "company": case.company, "related_companies": list(case.related_companies),
                "stock_code": case.stock_code, "risk_type": case.risk_type, "summary": case.summary,
                "relation_chain": list(case.relation_chain), "question": case.question,
                "benchmark_as_of": case.benchmark_as_of, "source_title": case.source_title,
                "source_url": case.source_url, "document_count": len(documents),
                "patterns": [{"code": pattern.code, "label": pattern.label, "count": counts[pattern.code]}
                             for pattern in PATTERNS if pattern.code in counts],
            })
        return {"cases": cases, "notice": CASE_NOTICE}


def snapshot_identity(etl: Mapping) -> dict:
    return {"namespace": etl.get("namespace"), "run_id": etl.get("run_id")}
