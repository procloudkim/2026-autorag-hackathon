import json
from urllib.parse import urlsplit

import streamlit as st


def render_coverage(coverage: dict) -> None:
    evidence = coverage.get("evidence", {})
    graph = coverage.get("graph", {})
    search = coverage.get("autorag", {})
    qwen = coverage.get("qwen", {}).get("status", "unknown")
    generation = {
        "not_run": "미호출", "unverified_missing_key": "키 미등록 / 미호출",
        "verified": "호출 및 인용 검증", "abstained": "응답에서 유보",
        "unverified_output": "응답 검증 실패",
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


def render_path(path: dict) -> None:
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
    for kind, ref in zip(path.get("relations", []), path.get("evidence_ids", [])):
        st.caption(f"{kind}  /  {ref}")


def render_citation(source: dict, key: str) -> None:
    ref = source["evidence_id"]
    st.text(source.get("title") or ref)
    st.caption("  /  ".join(filter(None, (source.get("published_at"), source.get("location"), ref))))
    if source.get("quote"):
        st.text(source["quote"])
    url = source_url(source.get("source_url"))
    if url:
        st.link_button(f"원문 열기 ({ref})", url, key=key)


def render_card(card: dict, index: int) -> None:
    with st.container(border=True):
        st.subheader(card.get("title") or f"근거 카드 {index}", anchor=False)
        if card.get("summary"):
            st.text(card["summary"])
        render_path(card.get("graph_path", {}))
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
