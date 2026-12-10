import json
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st


def public_receipt(result: dict) -> dict:
    coverage = result["coverage"]
    execution = result["execution"]
    search = coverage.get("autorag", {})
    qwen = coverage.get("qwen", {})

    def select(row, keys):
        return {key: row[key] for key in keys if key in row}

    timing = ("started_at", "elapsed_ms")
    sources = []
    for row in search.get("retrieved_sources", []):
        source = select(row, ("evidence_id", "document_id", "title", "published_at", "location"))
        source["source_url"] = source_url(row.get("source_url"))
        sources.append(source)
    qwen_call_fields = (*timing, "purpose", "requested_model", "response_model", "http_status")
    excerpt = qwen.get("verified_excerpt")
    return {
        "company": result["company"], "cutoff": result["cutoff"],
        "execution": {
            **select(execution, ("id", "started_at")),
            "cpu_embedding": select(execution.get("cpu_embedding", {}), ("status", "scope")),
        },
        "coverage": {
            "autorag": {
                **select(search, ("status", "methods", "stale", "evidence_ids")), "retrieved_sources": sources,
                "call": select(search["call"], timing) if search.get("call") else None,
            },
            "qwen": {
                "status": qwen.get("status"),
                "call": select(qwen["call"], qwen_call_fields) if qwen.get("call") else None,
                "verified_excerpt": select(excerpt, ("evidence_id", "quote")) if qwen.get("status") == "verified" and excerpt else None,
            },
        },
    }


def render_execution(result: dict) -> None:
    if not result.get("execution"):
        return
    receipt = public_receipt(result)
    run = receipt["execution"]
    with st.expander(f"실행 기록 및 다운로드  |  {run['id']}"):
        st.text(f"실행 ID  {run['id']}\n시작 시각 (UTC)  {run['started_at']}\nCPU 임베딩  {run['cpu_embedding'].get('status', 'unknown')}")
        for stage, name in (("autorag", "AutoRAG"), ("qwen", "Qwen")):
            call = receipt["coverage"][stage]["call"]
            st.markdown(f"**{name} 호출**")
            if call:
                st.text(f"{call['started_at']}  /  {call['elapsed_ms']} ms")
                if stage == "qwen":
                    st.text(f"용도 {call.get('purpose')}  /  요청 모델 {call.get('requested_model')}  /  응답 모델 {call.get('response_model') or '미확인'}")
                    st.caption(f"HTTP 상태 {call.get('http_status') or '미확인'}")
                else:
                    for source in receipt["coverage"]["autorag"]["retrieved_sources"]:
                        st.caption(f"{source['evidence_id']}  /  {source.get('location', '')}")
            else:
                st.text("호출 기록 없음")
        st.download_button("실행 증빙 JSON 저장", json.dumps(receipt, ensure_ascii=False, indent=2),
                           file_name=f"riskgraph-{run['id']}.json", mime="application/json", on_click="ignore")


def display_case(company: str) -> dict:
    path = Path(__file__).resolve().parents[2] / "data/web-evidence.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return next((case for case in data["cases"] if case["company"] == company), {})


def cited_items(items: list, cutoff: str, retrieved: set[str]) -> list:
    eligible = []
    for item in items:
        refs = item.get("citations", [])
        if item.get("event_date", cutoff) <= cutoff and refs and all(
            ref["evidence_id"] in retrieved and ref.get("published_at") and ref["published_at"] <= cutoff
            for ref in refs
        ):
            eligible.append(item)
    return eligible


def render_timeline(events: list[dict]) -> None:
    if not events:
        return
    st.subheader("공시 사건 타임라인", anchor=False)
    for i, event in enumerate(events):
        with st.expander(f"{event['event_date']}  |  {event['label']}"):
            for j, source in enumerate(event["citations"]):
                render_citation(source, f"event-{i}-{j}")


def render_coverage(coverage: dict) -> None:
    evidence = coverage.get("evidence", {})
    graph = coverage.get("graph", {})
    search = coverage.get("autorag", {})
    qwen = coverage.get("qwen", {}).get("status", "unknown")
    generation = {
        "not_run": "미호출", "unverified_missing_key": "키 미등록 / 미호출",
        "verified": "호출 및 인용 검증", "abstained": "응답에서 유보",
        "unverified_output": "응답 검증 실패",
        "unverified_configuration": "설정 미확인", "unverified_transport": "통신 실패",
        "unverified_provider_rejection": "요청 거절",
        "unverified_worker_timeout": "생성 시간 초과",
    }
    columns = st.columns(3)
    columns[0].metric("기준일 이내 근거", str(evidence.get("eligible", "미확인")))
    columns[1].metric("Neo4j 관계 경로", str(len(graph["paths"])) if "paths" in graph else "미확인")
    columns[2].metric("Qwen 생성", generation.get(qwen, "미확인"))
    st.caption(f"AutoRAG 검색 상태 {search.get('status', 'unknown')}  /  "
               f"Neo4j 조회 상태 {graph.get('status', 'unknown')}  /  Qwen 호출 상태 {qwen}")
    if search.get("methods"):
        st.text("검색 방식  " + ", ".join(search["methods"]))


def source_url(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme in {"https", "http"} and parsed.hostname and parsed.username is None:
            return value
    except ValueError:
        pass
    return None


def render_path(path: dict, sources: dict, card_number: int) -> None:
    names = path.get("entities", [])
    if not names:
        return
    st.markdown("**근거 관계 경로**")
    st.text(" → ".join(names))
    nodes = [f'n{i} [label={json.dumps(name, ensure_ascii=False)}]' for i, name in enumerate(names)]
    edges = [f"n{i} -> n{i+1}" for i in range(len(names) - 1)]
    st.graphviz_chart(
        'digraph { rankdir=LR; bgcolor="transparent"; '
        'node [shape=box, style="rounded,filled", fillcolor="#EDF6F4", color="#49827C", fontcolor="#183B39"]; '
        'edge [color="#53756E"]; ' + "; ".join(nodes + edges) + "; }",
        width="stretch", alt=" → ".join(names),
    )
    for i, (kind, ref) in enumerate(zip(path.get("relations", []), path.get("evidence_ids", []))):
        with st.expander(f"{i + 1}. {names[i]} → {names[i + 1]}"):
            st.text(kind)
            if ref in sources:
                render_citation(sources[ref], f"edge-{card_number}-{i}")


def render_citation(source: dict, key: str) -> None:
    ref = source["evidence_id"]
    st.text(source.get("title") or ref)
    st.caption("  /  ".join(filter(None, (source.get("published_at"), source.get("location"), ref))))
    if source.get("quote"):
        with st.expander(f"원문 발췌 보기 ({ref})"):
            st.text(source["quote"])
    url = source_url(source.get("source_url"))
    if url:
        st.link_button(f"원문 열기 ({ref})", url, key=key)


def render_card(card: dict, index: int, notes: list[dict]) -> None:
    with st.container(border=True):
        st.subheader(card.get("title") or f"근거 카드 {index}", anchor=False)
        if card.get("summary"):
            st.text(card["summary"])
        sources = {s["evidence_id"]: s for s in card.get("citations", []) + card.get("mitigations", [])}
        labels = {"fact": "확인된 사실", "conditional": "조건부 영향", "mitigation": "완화 근거", "uncertainty": "미확인 사항"}
        for note in notes:
            st.markdown(f"**{labels[note['kind']]}**")
            st.text(note["text"])
            st.caption(", ".join(ref["evidence_id"] for ref in note["citations"]))
        condition_id = card.get("conditional_evidence_id")
        if condition_id in sources:
            with st.expander(f"위험 발생 조건과 잠재적 영향의 원문 ({condition_id})"):
                for key, heading in (("risk_trigger", "발생 조건"), ("potential_impact", "잠재적 영향")):
                    if card.get(key):
                        st.markdown(f"**{heading}**")
                        st.text(card[key])
        render_path(card.get("graph_path", {}), sources, index)
        st.markdown("**원문 근거**")
        for number, source in enumerate(card.get("citations", [])):
            render_citation(source, f"source-{index}-{number}")
        st.markdown("**반증과 완화 근거**")
        mitigations = card.get("mitigations", [])
        if not mitigations:
            st.caption("이 경로에 연결된 완화 근거를 확보하지 못했습니다.")
        for number, source in enumerate(mitigations):
            render_citation(source, f"mitigation-{index}-{number}")
        if card.get("uncertainty"):
            st.markdown("**판단 유보**")
            st.text(card["uncertainty"])
        if card.get("generated_claims"):
            st.markdown("**Qwen이 선택한 원문 인용**")
            for claim in card["generated_claims"]:
                st.text(claim["quote"])
                st.caption(claim["evidence_id"])
