"""HTTP entry point of the RiskGraph research workspace."""

from datetime import date
import os
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from riskgraph.api import create_app, run_analysis, verified_snapshot
from riskgraph.domain.disclosure_patterns import PATTERN_BY_CODE


DAY_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
UNAVAILABLE = "워크스페이스 데이터를 지금 불러올 수 없습니다."
ASK_UNAVAILABLE = "분석 서비스를 사용할 수 없습니다."
ETL_WITHHELD = "원문 ETL 적재 실행을 확인할 수 없어 관계와 인용의 표시를 보류합니다."
TRACE_WITHHELD = "ETL 실행과 관계의 원문 위치가 일치하지 않아 결과 표시를 보류합니다."
INVALID_DAY = "기준일은 실제 달력의 날짜여야 합니다."


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    company: str = Field(min_length=1, max_length=100)
    as_of: str = Field(pattern=DAY_PATTERN)
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("as_of")
    @classmethod
    def validate_calendar_day(cls, value: str) -> str:
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError(INVALID_DAY) from None


def local_workspace():
    from riskgraph.adapters.workspace_runtime import LocalWorkspacePorts
    from riskgraph.application.workspace import Workspace

    return Workspace(LocalWorkspacePorts())


def local_facts():
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    return LocalAnalysisPorts()


def calendar_day(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(status_code=422, detail=INVALID_DAY) from None


def company_name(value: str) -> str:
    name = value.strip()
    if not 1 <= len(name) <= 100:
        raise HTTPException(status_code=422, detail="기업명은 1자 이상 100자 이하로 입력하세요.")
    return name


def condition_codes(value: str | None) -> list[str]:
    codes = [code.strip() for code in (value or "").split(",") if code.strip()]
    if any(code not in PATTERN_BY_CODE for code in codes):
        raise HTTPException(status_code=422, detail="지원하지 않는 공시 패턴 조건입니다.")
    return codes


def default_dist() -> Path:
    configured = os.getenv("RISKGRAPH_WORKSPACE_DIST")
    return Path(configured) if configured else Path(__file__).resolve().parents[2] / "frontend" / "dist"


def answer(result: dict, company: str, as_of: str, question: str) -> dict:
    from riskgraph.presentation import public_receipt, traceable_card

    coverage = result["coverage"]
    etl = coverage.get("etl", {})
    cards, reason = result["cards"], None
    if etl.get("status") != "ready" or not etl.get("run_id") or not etl.get("namespace"):
        cards, reason = [], ETL_WITHHELD
    elif not all(traceable_card(card, etl, as_of) for card in cards):
        cards, reason = [], TRACE_WITHHELD
    receipt = public_receipt(result)
    if reason:
        receipt["coverage"]["openai"]["verified_evidence"] = []
        receipt["coverage"]["qwen"]["verified_excerpt"] = None
    evidence, graph, search = coverage.get("evidence", {}), coverage.get("graph", {}), coverage.get("autorag", {})
    return {
        "company": company, "as_of": as_of, "question": question,
        "display": "withheld" if reason else "cards", "withheld_reason": reason,
        "pledged_total": None if reason else result.get("pledged_total"),
        "filing_words": result.get("filing_words", []),
        "selected": [] if reason else result.get("selected", []),
        "closest": [] if reason else result.get("closest", []),
        "cards": cards, "warnings": list(result["warnings"]),
        "summary": {
            "eligible": evidence.get("eligible", 0),
            "candidate_document_count": evidence.get("candidate_document_count", 0),
            "graph_status": graph.get("status", "not_run"), "graph_path_count": len(graph.get("paths", [])),
            "autorag_status": search.get("status", "not_run"), "autorag_methods": list(search.get("methods", [])),
            "openai_status": coverage.get("openai", {}).get("status", "not_run"),
            "qwen_status": coverage.get("qwen", {}).get("status", "not_run"),
        },
        "receipt": receipt,
    }


def create_workspace_app(workspace_factory=local_workspace, analyzer=run_analysis, readiness=verified_snapshot,
                         dist: Path | str | None = None, facts=local_facts) -> FastAPI:
    service = create_app(analyzer, readiness)

    def read(view):
        try:
            return view(workspace_factory())
        except Exception:
            raise HTTPException(status_code=503, detail=UNAVAILABLE) from None

    @service.get("/api/v1/companies")
    def companies() -> dict:
        return read(lambda workspace: workspace.companies())

    @service.get("/api/v1/workspace")
    def company_workspace(company: str = Query(max_length=400), as_of: str = Query(pattern=DAY_PATTERN)) -> dict:
        name, day = company_name(company), calendar_day(as_of)
        return read(lambda workspace: workspace.company_view(name, day))

    @service.get("/api/v1/screener")
    def screener(as_of: str = Query(pattern=DAY_PATTERN), conditions: str | None = Query(None, max_length=400),
                 min_matches: int = Query(1, ge=0, le=20),
                 scope: str = Query("verified", pattern=r"^(verified|market)$"),
                 limit: int = Query(100, ge=1, le=500)) -> dict:
        day, codes = calendar_day(as_of), condition_codes(conditions)
        return read(lambda workspace: workspace.screener(day, codes, min_matches, scope=scope, limit=limit))

    @service.get("/api/v1/cases")
    def cases() -> dict:
        return read(lambda workspace: workspace.cases())

    @service.get("/api/v1/boundaries")
    def boundaries() -> dict:
        return read(lambda workspace: workspace.boundaries())

    @service.post("/api/v1/ask")
    def ask(request: AskRequest) -> dict:
        try:
            result = analyzer(request.company, request.as_of, request.question)
            return answer(result, request.company, request.as_of, request.question)
        except Exception:
            raise HTTPException(status_code=503, detail=ASK_UNAVAILABLE) from None

    def stored(view, empty: dict) -> dict:
        """The fact store is optional, so a missing one is an answer of its own and not a failure."""
        from riskgraph.application.analysis import AnalysisUnavailable

        try:
            return {"status": "ready", **view(facts())}
        except AnalysisUnavailable:
            return {"status": "not_connected", **empty}
        except Exception:
            raise HTTPException(status_code=503, detail=UNAVAILABLE) from None

    @service.get("/api/v1/facts/companies")
    def fact_companies(after: BackgroundTasks) -> dict:
        found = stored(lambda ports: {"companies": [
            {"name": row["company"], **{key: row[key] for key in ("names", "documents", "first_day", "last_day")}}
            for row in ports.fact_companies()]}, {"companies": []})
        if found["status"] == "ready":  # the screen asks this when it opens, so the model is read while the question is typed
            after.add_task(lambda: facts().near("", []))
        return found

    @service.post("/api/v1/facts")
    def fact_lookup(request: AskRequest) -> dict:
        from riskgraph.application.analysis import AnalysisUnavailable, largest_holder
        from riskgraph.application.fact_lookup import lookup

        def named_by_filings(ports):
            """Who the largest shareholder is stands in the filings of the other tabs, whose store may be missing."""
            try:
                return largest_holder(ports.evidence(), request.company, request.as_of) if "최대주주" in request.question else None
            except AnalysisUnavailable:
                return None

        asked = {"company": request.company, "as_of": request.as_of, "question": request.question}
        return stored(lambda ports: asked | lookup(ports.catalog, ports.standing_facts, request.company, request.question,
                                                   request.as_of, ports.near, largest_holder=named_by_filings(ports)),
                      asked | {"pledged_total": None, "items": [], "by_meaning": False})

    built = Path(dist) if dist is not None else default_dist()
    if (built / "index.html").is_file():
        service.mount("/", StaticFiles(directory=built, html=True), name="workspace-frontend")
    return service


app = create_workspace_app()
