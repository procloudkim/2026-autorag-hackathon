"""Read-only research workspace views over the same point-in-time evidence as the analysis."""

from datetime import date, timedelta
from typing import Iterable, Mapping, Protocol, Sequence

from riskgraph.application.analysis import Evidence, path_kind
from riskgraph.domain.case_library import CASES, Case
from riskgraph.domain.disclosure_patterns import (
    PATTERN_BY_CODE, PATTERNS, classify, matched_patterns, screen, selected_patterns,
)


DART_VIEWER = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
MARKET_DISCLAIMER = "시장 전체 범위는 공시 목록의 제목과 접수일만 사용합니다. 원문 대조 근거는 네 기업에만 있습니다."
BEFORE_INDEX_NOTICE = "기준일이 공시 목록 수집 기간보다 앞서 표시할 기업이 없습니다."
AFTER_INDEX_NOTICE = "공시 목록 수집 기간 이후의 공시는 포함하지 않습니다."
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

    def boundaries(self) -> dict:
        """Days on which a read model can change: one cached body serves each interval between them."""
        library, _ = self.verified_library()
        read_index = getattr(self.ports, "disclosure_index", None)
        return {
            "verified": calendar_days(item.published_at for item in library),
            "market": market_boundaries(read_index()) if callable(read_index) else [],
        }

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

    def screener(self, as_of: str, conditions: Sequence[str] | None, min_matches: int,
                 scope: str = "verified", limit: int = 100) -> dict:
        selected = selected_patterns(conditions or [pattern.code for pattern in PATTERNS])
        library, etl = self.verified_library()
        issuers = self.ports.issuers()
        if scope == "market":
            return self.market_screen(as_of, selected, min_matches, limit, etl, issuers)
        documents_by_company = {}
        for company in issuers:
            documents, _ = company_documents(library, company, as_of)
            documents_by_company[company] = [
                {key: document[key] for key in ("document_id", "title", "published_at", "source_url")}
                for document in documents
            ]
        published = {item.document_id: item.published_at for item in library if item.published_at <= as_of}
        rows = [{"company": row["company"], "dart_corp_code": issuers[row["company"]][0],
                 **{key: row[key] for key in ("matched_count", "latest_matched_at", "document_count", "matched")},
                 "workspace": True, "market": None, "stock_code": None}
                for row in screen(documents_by_company, selected, min_matches)]
        return {
            "as_of": as_of, "scope": "verified", "snapshot": snapshot_identity(etl),
            "universe": {
                "company_count": len(issuers), "document_count": len(published),
                "first_published_at": min(published.values(), default=None),
                "last_published_at": max(published.values(), default=None), "index": None,
            },
            "patterns": pattern_catalog(), "selected": list(selected), "min_matches": min_matches,
            "rows": rows[:limit], "total_rows": len(rows), "row_limit": limit,
            "insufficient": [{"company": company, "dart_corp_code": issuers[company][0], "reason": "no_documents"}
                             for company in sorted(issuers) if not documents_by_company[company]],
            "disclaimer": SCREEN_DISCLAIMER, "notices": [],
        }

    def market_screen(self, as_of: str, selected: Sequence[str], min_matches: int, limit: int,
                      etl: Mapping, issuers: Mapping[str, tuple[str, str]]) -> dict:
        """Screen every listed company of the collected filing list, using titles and receipt dates only."""
        index = self.ports.disclosure_index()
        companies = index_companies(index, as_of)
        verified_codes = {code for code, _ in issuers.values()}
        rows = []
        for code, company in companies.items():
            matched = matched_patterns(company["documents"], selected)
            if len(matched) >= min_matches:
                rows.append({
                    "company": company["label"], "dart_corp_code": code, "matched_count": len(matched),
                    "latest_matched_at": max((match["latest_published_at"] for match in matched), default=None),
                    "document_count": len(company["documents"]), "matched": matched,
                    "workspace": code in verified_codes, "market": company["market"], "stock_code": company["stock_code"],
                })
        rows.sort(key=lambda row: (row["company"], row["dart_corp_code"]))
        rows.sort(key=lambda row: (row["matched_count"], row["latest_matched_at"] or ""), reverse=True)
        days = [document["published_at"] for company in companies.values() for document in company["documents"]]
        notices = []
        if as_of < index["period_start"]:
            notices.append(BEFORE_INDEX_NOTICE)
        elif as_of > index["period_end"]:
            notices.append(AFTER_INDEX_NOTICE)
        return {
            "as_of": as_of, "scope": "market", "snapshot": snapshot_identity(etl),
            "universe": {
                "company_count": len(companies), "document_count": len(days),
                "first_published_at": min(days, default=None), "last_published_at": max(days, default=None),
                "index": {
                    "source": index["source"], "period_start": index["period_start"], "period_end": index["period_end"],
                    "markets": list(index["markets"].values()),
                    "disclosure_types": list(index["disclosure_types"].values()),
                    "row_count": index["row_count"], "fetched_at": index["fetched_at"],
                    "complete": all(query["complete"] for query in index["queries"]),
                },
            },
            "patterns": pattern_catalog(), "selected": list(selected), "min_matches": min_matches,
            "rows": rows[:limit], "total_rows": len(rows), "row_limit": limit, "insufficient": [],
            "disclaimer": SCREEN_DISCLAIMER + " " + MARKET_DISCLAIMER, "notices": notices,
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


def pattern_catalog() -> list[dict]:
    return [{"code": pattern.code, "label": pattern.label, "description": pattern.description} for pattern in PATTERNS]


def index_companies(index: Mapping, as_of: str) -> dict[str, dict]:
    """Group the filing list by company code, keeping filings received on or before the day."""
    companies: dict[str, dict] = {}
    for code, name, stock_code, market, title, receipt_no, published_at in index["rows"]:
        if published_at > as_of:
            continue
        company = companies.setdefault(code, {
            "label": name, "stock_code": stock_code or None, "market": index["markets"].get(market), "documents": [],
        })
        company["documents"].append({
            "document_id": "DART-" + receipt_no, "title": title, "published_at": published_at,
            "source_url": DART_VIEWER + receipt_no,
        })
    names: dict[str, int] = {}
    for company in companies.values():
        names[company["label"]] = names.get(company["label"], 0) + 1
    for code, company in companies.items():
        if names[company["label"]] > 1:
            company["label"] = f"{company['label']} ({code})"
    return companies


def snapshot_identity(etl: Mapping) -> dict:
    return {"namespace": etl.get("namespace"), "run_id": etl.get("run_id")}


def calendar_days(values: Iterable[str]) -> list[str]:
    """Sorted distinct ISO days. Any other value is refused because buckets compare days as text."""
    days = set(values)
    for day in days:
        if not isinstance(day, str) or len(day) != 10 or date.fromisoformat(day).isoformat() != day:
            raise ValueError("boundary is not an ISO calendar day")
    return sorted(days)


def market_boundaries(index: Mapping) -> list[str]:
    """Receipt days change the rows. The period start and the day after its end change the notices."""
    after_period = (date.fromisoformat(index["period_end"]) + timedelta(days=1)).isoformat()
    return calendar_days([*(row[6] for row in index["rows"]), index["period_start"], after_period])


def bucket_day(as_of: str, days: Iterable[str]) -> str | None:
    """Greatest boundary on or before the day, or None before the first one (the public bucket "none").

    A read model depends on as_of only through published_at <= as_of, the echoed as_of and the market
    period notices, so the body computed at the bucket day answers every day of that interval.
    """
    return max((day for day in days if day <= as_of), default=None)
