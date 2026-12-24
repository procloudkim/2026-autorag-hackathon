import json
import os
from pathlib import Path
from datetime import date

import httpx
import streamlit as st

from riskgraph.presentation import render_card, render_citation, render_coverage, render_execution, render_timeline, traceable_card


CASES = {
    "신라젠": ("215600", "2019-07-10", "임상시험 결과가 부정적일 경우 연구개발 성과 외에 어떤 재무적 영향이 발생할 수 있는가?"),
    "태영건설": ("009410", "2023-06-30", "재무제표상 차입금 이외에 특정 조건에서 회사가 추가로 부담할 가능성이 있는 채무는 무엇인가?"),
    "영풍제지": ("006740", "2023-08-31", "최대주주의 자금조달 구조가 해당 기업의 지분 및 경영권에 영향을 줄 수 있는가?"),
}


def issuer_directory():
    catalog = Path(__file__).resolve().parents[2] / "data/filing-recipe/source-catalog.jsonl"
    rows = map(json.loads, catalog.read_text(encoding="utf-8").splitlines())
    return {row["filing_company"]: (row["dart_corp_code"], row["cutoff"]) for row in rows
            if row["time_partition"] == "as_of" and row["parts"]}


def submit_question(company, cutoff, question, prior=""):
    question = question.strip()
    if not question:
        st.error("분석 질문을 입력하세요.")
        return False
    query = f"이전 질문: {prior}\n후속 질문: {question}" if prior else question
    if len(query) > 2000:
        st.error("이전 질문과 후속 질문을 합해 2,000자 이내로 입력하세요.")
        return False
    payload = {"company": company, "cutoff": cutoff, "question": query}
    api = os.getenv("RISKGRAPH_API_URL", "http://127.0.0.1:8000")
    try:
        with st.spinner("기준일까지 공개된 근거를 찾고 있습니다."), httpx.Client(
            base_url=api, timeout=httpx.Timeout(120.0, connect=3.0), trust_env=False
        ) as client:
            response = client.post("/analyze", json=payload)
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError):
        st.error("분석 API에서 결과를 받지 못했습니다. API 실행 상태를 확인한 뒤 다시 시도하세요.")
        return False
    st.session_state.analysis_result = (payload, result)
    st.session_state.last_question = question
    return True


def main():
    st.set_page_config(page_title="RiskGraph | 시점별 기업 분석", layout="centered")
    st.title("RiskGraph")
    st.write("분석 기준일까지 공개된 공시와 보고서에서 위험 요인과 반증을 확인하세요.")
    directory = issuer_directory()
    companies = [name for name in CASES if name in directory] + sorted(set(directory) - CASES.keys())
    def company_label(name):
        stock = CASES[name][0] + " / " if name in CASES else ""
        return f"{name} ({stock}DART {directory[name][0]})"
    company = st.selectbox("분석 기업", companies, format_func=company_label,
                           help="공시 자료에 있는 당시 기업명이나 DART 기업코드를 입력해 검색하세요.")
    _, benchmark = directory[company]
    example = CASES[company][2] if company in CASES else "당시 공개된 공시에서 확인할 수 있는 계약 조건은 무엇인가요?"
    with st.form(f"analysis-{company}"):
        cutoff = st.date_input("분석 기준일", value=date.fromisoformat(benchmark), min_value=date(1900, 1, 1), max_value=date.today(), format="YYYY-MM-DD", key=f"cutoff-{company}")
        question = st.text_area("분석 질문", value=example, max_chars=2000, key=f"question-{company}")
        submitted = st.form_submit_button("근거 분석", type="primary")

    if submitted:
        st.session_state.pop("analysis_result", None)
        if not submit_question(company, cutoff.isoformat(), question):
            return

    previous = st.session_state.get("analysis_result")
    if previous and previous[0]["company"] == company:
        payload, result = previous
        st.divider()
        st.header(f"{company} 분석 결과")
        st.caption(f"분석 기준일 {payload['cutoff']}")
        st.text(payload["question"])
        if result.get("filing_words"):
            st.caption(f"질문에 나온 말을 공시에서 쓰는 이름으로도 찾았습니다. 함께 찾은 이름: {', '.join(result['filing_words'])}")
        with st.form(f"followup-{company}", clear_on_submit=True):
            followup = st.text_input("후속 질문", key=f"followup-input-{company}", max_chars=2000)
            if st.form_submit_button("후속 질문 분석") and submit_question(
                company, payload["cutoff"], followup, st.session_state.last_question
            ):
                st.rerun()
        for warning in result["warnings"]:
            st.warning(warning)
        etl = result["coverage"].get("etl", {})
        if etl.get("status") != "ready" or not etl.get("run_id") or not etl.get("namespace"):
            st.warning("원문 ETL 적재 실행을 확인할 수 없어 관계와 인용의 표시를 보류합니다.")
            return
        st.caption(f"ETL 실행 {etl['run_id']}  /  그래프 공간 {etl['namespace']}")
        st.caption(f"적재한 문서 ID {etl['document_count']}개  /  원문 및 색인 캡처 {etl['capture_count']}개")
        if not all(traceable_card(card, etl, payload["cutoff"]) for card in result["cards"]):
            st.warning("ETL 실행과 관계의 원문 위치가 일치하지 않아 결과 표시를 보류합니다.")
            return
        render_timeline(result["cards"], payload["cutoff"])
        render_coverage(result["coverage"])
        render_execution(result)
        if not result["cards"]:
            st.info("판단 유보. 선택한 기준일과 질문에 대해 제시할 수 있는 근거 카드가 없습니다.")
        quotes = result.get("selected") or result.get("closest", [])
        if result.get("selected"):
            st.subheader("질문에 맞춰 고른 원문")
            st.caption("Qwen이 공시에서 고른 부분입니다. 모델이 새로 쓴 문장은 없습니다.")
        elif quotes:
            st.subheader("질문과 가까운 원문")
            st.caption("모델이 고른 답이 아닙니다. 서버가 공시에서 질문의 글자나 항목 이름과 많이 겹치는 부분을 골랐으며, 질문의 답이 없을 수도 있습니다.")
        for number, source in enumerate(quotes):
            st.text(source["quote"])
            render_citation({**source, "quote": None}, f"quote-{number}")
        for index, card in enumerate(result["cards"], start=1):
            render_card(card, index)


if __name__ == "__main__":
    main()
