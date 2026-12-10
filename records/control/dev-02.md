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

## 최신 웹 기획 실행 증빙

[같은 실행의 계약](../../docs/dev02-execution-evidence.md)과 [1002.09~11](../../docs/adr/1002-point-in-time-analysis.md)을 갱신했습니다. 실제 신라젠 API 요청의 실행 ID는 `[private session reference omitted]`, AutoRAG 시작은 `2026-12-10T06:14:12.443Z`, 지연은 2,134ms였습니다. 같은 응답에서 검증된 검색 출처 3건, Qwen `unverified_missing_key` 및 `call=null`, CPU 임베딩 `not_used`를 확인했습니다. [실행 증빙 JSON](dev-02-evidence/linked-execution.json), [단위 및 실제 HTTP 테스트 11건](dev-02-evidence/linked-execution-tests.log).

TDD는 실행 ID 키 부재와 HTTP 상태 키 부재의 실패를 각각 확인한 후 구현하여 통과했습니다. 소유 파일은 기존 응용 계층과 Qwen 어댑터, 단위 테스트 및 증빙 문서입니다. RAG-오케에는 UI와 README 연결용 필드를, 제출 담당에는 폼과 영상의 실행 연결 방식과 TTS 공식 문서를 전달했습니다. 행사 TTS 권한 미확인으로 시도하지 않았고 사용자가 직접 제출합니다.

### 등록 후 Qwen과 화면의 동일 실행

실제 Streamlit AppTest → 로컬 FastAPI → AutoRAG 및 행사 제공 Qwen → 공개 증빙 다운로드 버튼까지 검증했습니다. 신라젠 기준일 2019-07-10, 질문은 “임상 무용성 평가가 전환사채의 수익률과 상환 부담에 어떻게 연결되는가?”입니다. 동일 실행 `[private session reference omitted]`에서 AutoRAG는 `2026-12-10T06:21:53.697Z`, 1,899ms, 출처 3건, Qwen은 `2026-12-10T06:21:56.141Z`, 21,387ms, `qwen3.7-plus`, HTTP 200, verified였습니다. 인용은 `SL-KIND-20190319002301-20C`이며 키, 팀 엔드포인트와 제공자 요청 ID는 파일에 없습니다. [다운로드와 동일한 공개 증빙](dev-02-evidence/ui-public-receipt.json), [화면 및 API 검증](dev-02-evidence/ui-final-test.log).

키 등록 전과 검증 실패 예시는 별도 실행입니다. DNS 대기가 길어진 요청을 확인한 뒤 Qwen만 별도 프로세스의 35초 전체 제한을 적용했습니다. timeout 대역 및 완전한 JSON 코드 울타리 red/green을 확인했습니다. 이후 화면/API 검증은 실제 24.37초에 통과했습니다. 제공자 주소와 TLS를 변경하지 않았습니다.

TTS는 제출 담당이 승인된 행사 환경에서 `qwen3-tts-flash` / Serena의 한국어 WAV 생성 및 디코딩을 확인했다고 보고했습니다. 최종 영상에 넣은 시각은 아직 받지 않았습니다. 제작 근거는 출력 루트 `2026-12-10/video/PRODUCTION.md`에서 담당자가 관리합니다. 이 WSL 역할은 폼과 영상 게시를 실행하지 않았습니다.
