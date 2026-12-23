import json
import re
from urllib.parse import urlsplit

import streamlit as st


def public_receipt(result: dict) -> dict:
    coverage = result["coverage"]
    execution = result["execution"]
    search = coverage.get("autorag", {})
    openai = coverage.get("openai", {})
    qwen = coverage.get("qwen", {})

    def select(row, keys):
        return {key: row[key] for key in keys if key in row}

    timing = ("started_at", "elapsed_ms")
    sources = []
    for row in search.get("retrieved_sources", []):
        source = select(row, ("evidence_id", "document_id", "title", "published_at", "location", "source_sha256", "source_span"))
        source["source_url"] = source_url(row.get("source_url"))
        sources.append(source)
    selections = []
    if openai.get("status") == "verified":
        for item in openai.get("verified_evidence", []):
            entry = select(item, ("evidence_id", "document_id", "segment_id", "quote", "published_at",
                                  "location", "source_sha256", "source_span"))
            url = source_url(item.get("source_url"))
            if url:
                entry["source_url"] = url
            selections.append(entry)
    model_call_fields = (*timing, "purpose", "requested_model", "response_model", "http_status",
                         "input_tokens", "output_tokens")
    excerpt = qwen.get("verified_excerpt")
    return {
        "company": result["company"], "cutoff": result["cutoff"],
        "execution": {
            **select(execution, ("id", "started_at")),
            "cpu_embedding": select(execution.get("cpu_embedding", {}), ("status", "scope")),
        },
        "coverage": {
            "evidence": select(coverage.get("evidence", {}), ("status", "candidate_document_count", "candidate_document_ids")),
            "etl": select(coverage.get("etl", {}), ("status", "namespace", "run_id", "document_count", "capture_count")),
            "autorag": {
                **select(search, ("status", "methods", "stale", "evidence_ids")), "retrieved_sources": sources,
                "call": select(search["call"], timing) if search.get("call") else None,
            },
            "openai": {
                "status": openai.get("status"),
                "call": select(openai["call"], model_call_fields) if openai.get("call") else None,
                "verified_evidence": selections,
            },
            "qwen": {
                "status": qwen.get("status"),
                "call": select(qwen["call"], model_call_fields) if qwen.get("call") else None,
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
        for stage, name in (("autorag", "AutoRAG"), ("openai", "OpenAI 공시 원문 구간 선택"), ("qwen", "Qwen 답변 근거 선택")):
            call = receipt["coverage"][stage]["call"]
            st.markdown(f"**{name} 호출**")
            st.caption(f"상태 {receipt['coverage'][stage].get('status') or '미확인'}")
            if call:
                st.text(f"{call['started_at']}  /  {call['elapsed_ms']} ms")
                if stage in ("openai", "qwen"):
                    st.text(f"용도 {call.get('purpose')}  /  요청 모델 {call.get('requested_model')}  /  응답 모델 {call.get('response_model') or '미확인'}")
                    st.caption(f"HTTP 상태 {call.get('http_status') or '미확인'}")
                    if call.get("http_status") == 200 and receipt["coverage"][stage]["status"] == "verified":
                        selections = receipt["coverage"]["openai"]["verified_evidence"]
                        for number, source in enumerate(selections):
                            quote = source.get("quote")
                            if not quote:
                                continue
                            if stage == "qwen":
                                claim = receipt["coverage"]["qwen"]["verified_excerpt"]
                                if (not claim or claim.get("evidence_id") != source.get("evidence_id")
                                        or not claim.get("quote") or claim["quote"] not in quote):
                                    continue
                                quote = claim["quote"]
                            st.text(quote)
                            st.caption("  /  ".join(filter(None, (source.get("published_at"), source.get("location"),
                                                                  source.get("segment_id") or source.get("evidence_id")))))
                            if source.get("source_url"):
                                st.link_button(f"{name}의 공시 원문 ({source['evidence_id']})",
                                               source["source_url"], key=f"model-source-{stage}-{number}")
                else:
                    for source in receipt["coverage"]["autorag"]["retrieved_sources"]:
                        st.caption(f"{source['evidence_id']}  /  {source.get('location', '')}")
            else:
                st.text("호출 기록 없음")
        st.download_button("실행 증빙 JSON 저장", json.dumps(receipt, ensure_ascii=False, indent=2),
                           file_name=f"riskgraph-{run['id']}.json", mime="application/json", on_click="ignore")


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
        "unverified_worker_timeout": "생성 시간 초과", "not_run_no_verified_selection": "원문 선택 보류 / 미호출",
    }
    if "candidate_document_count" in evidence:
        st.caption(f"질문의 기업과 기준일에 해당하는 후보 공시 {evidence['candidate_document_count']}건")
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


def traceable_card(card: dict, etl: dict, cutoff: str) -> bool:
    path = card.get("graph_path", {})
    if any(path.get(key) != etl[key] for key in ("namespace", "run_id")):
        return False
    fields = ("document_id", "published_at", "location", "source_url", "source_sha256", "source_span")
    sources = {}
    for source in card.get("citations", []) + card.get("mitigations", []):
        key = source["evidence_id"]
        if key in sources and any(sources[key].get(k) != source.get(k) for k in fields):
            return False
        sources[key] = source
        if (not all(source.get(key) for key in fields) or source["published_at"] > cutoff
                or not source_url(source["source_url"]) or not re.fullmatch(r"[0-9a-f]{64}", source["source_sha256"])):
            return False
    lineage = path.get("lineage", [])
    ids = path.get("evidence_ids", [])
    names, kinds = path.get("entities", []), path.get("relations", [])
    if not ids or len(lineage) != len(ids) or len(kinds) != len(ids) or len(names) != len(ids) + 1:
        return False
    for i, (edge, evidence_id) in enumerate(zip(lineage, ids)):
        if (edge.get("from"), edge.get("kind"), edge.get("to")) != (names[i], kinds[i], names[i + 1]):
            return False
        source = sources.get(evidence_id)
        if not source or edge.get("evidence_id") != evidence_id or any(edge.get(k) != source[k] for k in fields):
            return False
    return True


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
    if source.get("source_span"):
        start, end = source["source_span"]
        st.caption(f"정규화한 원문의 문자 구간 [{start}, {end})")
    if source.get("source_sha256"):
        st.caption(f"원문 SHA-256  {source['source_sha256']}")
    if source.get("quote"):
        with st.expander(f"원문 발췌 보기 ({ref})"):
            st.text(source["quote"])
    url = source_url(source.get("source_url"))
    if url:
        st.link_button(f"원문 열기 ({ref})", url, key=key)


def render_timeline(cards: list, cutoff: str) -> None:
    documents = {}
    for number, card in enumerate(cards, 1):
        for source in card.get("citations", []) + card.get("mitigations", []):
            documents.setdefault(source["document_id"], (source, number))
    if not documents:
        return
    ordered = sorted(documents.values(), key=lambda item: (item[0]["published_at"], item[0]["document_id"]))
    rows = [{"날짜": s["published_at"], "문서": s.get("title") or s["document_id"], "구분": "공개일",
             "원문": source_url(s["source_url"])} for s, _ in ordered]
    rows.append({"날짜": cutoff, "문서": "분석 기준일", "구분": "분석 기준일"})
    st.subheader("공시 공개 시간선")
    st.caption("점은 이번 분석에 인용된 문서의 공개일입니다. 마름모는 분석 기준일입니다. 점을 누르면 원문이 열립니다. 검증된 거래일별 시세는 제공되지 않습니다.")
    st.vega_lite_chart(rows, {
        "mark": {"type": "point", "filled": True, "size": 130},
        "encoding": {
            "x": {"field": "날짜", "type": "temporal", "axis": {"format": "%Y-%m-%d", "title": None}},
            "y": {"field": "문서", "type": "nominal", "sort": None,
                  "axis": {"title": None, "labelLimit": 130}},
            "shape": {"field": "구분", "type": "nominal", "legend": None,
                      "scale": {"domain": ["공개일", "분석 기준일"], "range": ["circle", "diamond"]}},
            "color": {"value": "#13646C"}, "href": {"field": "원문", "type": "nominal"},
            "tooltip": [{"field": "문서"}, {"field": "구분"}, {"field": "날짜", "type": "nominal"}],
        },
    }, width="stretch")
    with st.expander("날짜별 공시와 근거 카드"):
        for source, number in ordered:
            text, link = st.columns([3, 1])
            text.text(f"{source['published_at']}  {source.get('title') or source['document_id']}")
            text.markdown(f"[근거 카드 {number}의 그래프로 이동](#riskgraph-card-{number})")
            link.link_button("공시 원문", source["source_url"], key=f"timeline-{source['document_id']}")


def render_card(card: dict, index: int) -> None:
    with st.container(border=True):
        st.subheader(card.get("title") or f"근거 카드 {index}", anchor=f"riskgraph-card-{index}")
        if card.get("path_kind") == "provenance":
            st.caption("출처 경로  /  DART 색인 기업 → 문서 → 원문 구간")
        elif card.get("path_kind") == "risk":
            st.caption("위험 분석 경로  /  공시에서 추출한 관계")
        if card.get("summary"):
            st.text(card["summary"])
        sources = {s["evidence_id"]: s for s in card.get("citations", []) + card.get("mitigations", [])}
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
