from datetime import date

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    company: str = Field(min_length=1, max_length=100)
    cutoff: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("cutoff")
    @classmethod
    def validate_calendar_day(cls, value: str) -> str:
        return date.fromisoformat(value).isoformat()


def run_analysis(company: str, cutoff: str, question: str) -> dict:
    from riskgraph.application.analysis import analyze

    return analyze(company=company, cutoff=cutoff, question=question)


def verified_snapshot() -> dict:
    from riskgraph.adapters.analysis_runtime import LocalAnalysisPorts

    ports = LocalAnalysisPorts()
    ports.evidence()
    return ports.etl()


def create_app(analyzer=run_analysis, readiness=verified_snapshot) -> FastAPI:
    service = FastAPI(title="RiskGraph")

    @service.get("/ready")
    def ready():
        try:
            return readiness()
        except Exception:
            raise HTTPException(status_code=503, detail="원문 스냅샷을 확인할 수 없습니다.") from None

    @service.post("/analyze")
    def analyze_request(request: AnalysisRequest) -> dict:
        try:
            return analyzer(request.company, request.cutoff, request.question)
        except Exception:
            raise HTTPException(status_code=503, detail="분석 서비스를 사용할 수 없습니다.") from None

    return service


app = create_app()
