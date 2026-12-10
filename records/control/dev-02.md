State: LOCAL_VERIFIED_WITH_QWEN_UNVERIFIED

# DEV-02 분석 서비스 인계

2026-12-10 15:12 KST. 사용자 개발 지시와 baseline `3613540864c8ba5cfc39bd5aa7177a6150c5259b` 이후 반영했습니다. [1002 결정](../../docs/adr/1002-point-in-time-analysis.md), [DEV-03 원문 및 그래프 계약](dev-03-contract.md)에 연결합니다. 개발 및 테스트 파일은 각각 `src/riskgraph/application/analysis.py`, `src/riskgraph/adapters/analysis_runtime.py`, `src/riskgraph/adapters/qwen.py`, `tests/unit/test_analysis.py`입니다. 발행 담당의 브랜치 작업은 수행하지 않았습니다.

## API 및 화면 계약

`analyze(company, cutoff, question)`의 반환 키는 `company`, `cutoff`, `cards`, `coverage`, `warnings`입니다. 카드에는 `status`, `title`, `summary`, `graph_path`, `citations`, `mitigations`, `uncertainty`가 있습니다. 검증된 조건과 영향이 같은 출처 문장에 있을 때 `risk_trigger`, `potential_impact`, `conditional_evidence_id`를 채웁니다. 검증된 Qwen 응답이 있을 때만 `generated_claims`를 연결합니다. `coverage.graph.paths`는 실제 Neo4j의 `entities`, `relations`, `evidence_ids`입니다. `coverage.autorag`는 실제 검색 근거 ID, 방법, stale 여부를 포함합니다. `coverage.qwen.status`는 이 실행에서 `unverified_missing_key`였고 기준일 이전 근거가 없는 요청에서는 `not_run`입니다.

## 실측 및 재현

기존 Python 3.12.3 가상환경에서 Streamlit 대표 질문 세 건을 모두 직접 호출했습니다. AutoRAG Lite `minsync-bm25`와 Neo4j 2-hop이 세 건에서 실제 동작했고 각 한 카드가 반환됐습니다. 신라젠 변형 질문도 성공했습니다. 신라젠 2019-03-18은 기준일 적격 근거가 0건이라 검색과 그래프를 호출하기 전에 유보했습니다. Qwen 키 미검증은 생성 결과에만 표시됩니다. Qwen 응답 및 인용 검증의 성공과 거절은 대역 테스트이며 실제 제공자 응답은 미실행입니다.

```bash
PYTHONPATH=src .scratch/runtime/rollback-py312/.venv/bin/python -B -m uvicorn riskgraph.api:app --host 127.0.0.1 --port 18032
# 다른 터미널
RISKGRAPH_LIVE_E2E=1 RISKGRAPH_API_URL=http://127.0.0.1:18032 \
  .scratch/runtime/rollback-py312/.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/integration/test_live_analysis.py
.scratch/runtime/rollback-py312/.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/unit/test_analysis.py
.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/unit/test_analysis.py tests/integration/test_api.py tests/integration/test_ui.py
```

[실제 API 테스트](dev-02-evidence/live-api.log)는 세 기업과 공개일 전 대조군 4건 통과. [Python 3.12 단위 테스트](dev-02-evidence/unit.log)는 5건 통과. [관리형 Python 3.15 회귀](dev-02-evidence/managed-regression.log)는 13건 통과. 최초 red는 응용 모듈 부재, 이어 공용 진입점의 어댑터 부재, 조건 발췌 키 부재였습니다. 각 구현 뒤 green을 관측했습니다. 실제 AutoRAG CLI가 `--`를 인식하지 않아 첫 실호출에 실패했고 문자가 고정된 접두어를 포함한 위치 인수로 시정했습니다.

조건 및 영향의 근거 ID는 신라젠 `SL-KIND-20190319002301-20C`, 태영건설 `TY-KIS-rs20230616-39-p2`입니다. 영풍제지는 공식 대량보유 및 담보계약의 존재 경로를 표시하고 확인되지 않은 실행이나 지배력 변동을 유보합니다. 별도 인덱스 재구축이나 원문 발행은 수행하지 않았습니다.
