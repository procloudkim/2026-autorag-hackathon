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

## GRAPH-ETL, OpenAI 추출과 독립 CI 시정

[ADR 1003](../../docs/adr/1003-etl-lineage-and-provider-grounding.md). 사용자가 추가 공개, 영상 및 출시를 보류해 로컬 코드와 실제 계보 검증만 진행했습니다. 앱은 `.scratch/dev03-etl/active.json`에서 활성 run을 읽거나 명시적인 로컬 `RISKGRAPH_ETL_ACTIVE` 포인터를 사용합니다. read-only DuckDB 적재의 문서, 발췌, 관계와 원천 테이블을 조회합니다. Raw SHA, 정규화 페이지 SHA, 원문 연속 offset 및 색인용 텍스트를 대조하고, 활성 namespace 및 run의 Neo4j 방향성 edge와 출처 정보를 같은 레코드와 다시 대조합니다. 옛 큐레이션 경로는 기본 조회에 사용하지 않습니다. 모델 출력으로 그래프를 생성하거나 수정하지 않습니다.

- 초기 실제 당일 응답 b2d6f941…은 활성 ETL 3개 문서/5캡처, AutoRAG와 Neo4j 성공, OpenAI 두 근거 검증, Qwen HTTP 200이나 인용 검증 실패였습니다. [초기 응답](dev-02-evidence/etl-grounding-live.json)
- 수정 후 실제 `POST /analyze` 성공 실행은 **[private session reference omitted]**입니다. 영풍제지 2023-08-18, DART 원문 표지 질문을 사용했습니다. 실제 적재 `dev03-etl-v1`의 run `cc730fa906b3dc956216c7be9b86240e69f678b97fd3a426442b95e7bac7ec65`에서 문서 `DART-20230818000424`의 두 엣지를 확인했습니다.
- OpenAI `gpt-6-luna` HTTP 200, UTC 06:34:00.390Z, 4,205ms. `DART-20230818000424-COVER [149,198)`과 `DART-20230818000424-PLEDGE [0,708)`을 실제 원문에 대조했습니다. Qwen `qwen3.7-plus` HTTP 200, UTC 06:34:04.827Z, 3,621ms. 모델이 선택한 COVER ID의 인용은 동일 OpenAI 검증 범위 안입니다. 독립 `assert_grounded(source_ranges())` 판정 통과. [실제 응답](dev-02-evidence/etl-final-eligible.json), [공개 가능 증빙](dev-02-evidence/etl-final-public-receipt.json)
- [공개일 전 2023-08-17](dev-02-evidence/etl-final-before.json)은 카드 0개, 두 모델 미호출이며 독립 `assert_prepublication`을 통과했습니다.
- 독립 CI의 두 503은 주입 포트에서 `etl`, `extract`가 누락돼 발생했습니다. 실제 포트 계약과 동일한 대역을 주입하고 검증 조건을 유지했습니다. [오프라인 회귀 37 통과, opt-in 2개 제외](dev-02-evidence/etl-regression.log). 종단 판정은 위 실제 HTTP 실행으로 별도 확인했습니다.

### 확대 ETL과 신규 발행결과 공시

활성 run `11a43a1bde50224c6b264e2dbeb1167e3fb4f76e83a05e98608af5104913cac0`의 독립 문서 36개, 원천 캡처 88개를 읽었습니다. 실제 신라젠 2019-03-21 `POST /analyze` 실행 `[private session reference omitted]`에서 새 DART `DART-20190321901014`가 Neo4j의 실제 납입 관계 `REPORTED_BOND_SETTLEMENT`와 출처 전용 경로에 각각 들어왔습니다. OpenAI가 확인한 새 공시 원문은 `[68,247)`이며 같은 실행에서 gpt-6-luna 200/verified, qwen3.7-plus 200/verified였습니다. [실제 응답](dev-02-evidence/etl-extended-new-disclosure.json)

`coverage.evidence.candidate_document_ids` 및 `candidate_document_count`는 기준일과 기업 기준의 적격 문서 전체를 나타내며 AutoRAG 순위, 조회 응답 및 카드 개수와 다릅니다. 이후 최종 활성 run `ed4bfee49f0cff7e7528ac5f3648ad0ed3819b755d32d73b8710765c4089e562`의 DuckDB, 원시 및 정규화 발췌 대조에서 영풍제지 2023-08-31 적격 공개 문서 ID를 9개 확인했습니다. [1003.09](../../docs/adr/1003-etl-lineage-and-provider-grounding.md)

### 영풍제지 확대 운영 재시험

질문은 “최대주주의 주식담보계약 내용과 확인 가능한 지분 관계를 알려주세요.”, 기준일은 2023-08-31입니다. 36개 전체 문서의 스냅샷에서 영풍제지 적격 후보 9건과 그래프 카드 4개가 반환됐습니다. 질의의 원문 용어와 부분 일치, 위험 관계 우선순위, 담보 표의 합계 구간을 적용했습니다. OpenAI에 사용자 질문을 보내지 않고, 이미 원천 SHA와 오프셋이 확인된 후보를 최대 10개로 한정합니다. 모델은 JSON Schema의 enum에서 구간 ID를 선택합니다. 앱은 선택 ID에 연결된 저장 원문에서 인용과 문자 범위를 복원합니다.

- 문자열 배열만 요청한 중간 비교에서 [ed4b](dev-02-evidence/etl-span-rank-ed4b.json)는 OpenAI HTTP 200이었으나 `unverified_output`, Qwen 미호출이었습니다. 당시 정확한 실패 하위 원인은 기록되지 않아 추정하지 않습니다.
- 최종 [ed4b 실제 증빙](dev-02-evidence/etl-span-rank-ed4b-enum-receipt.json)은 실행 `[private session reference omitted]`, OpenAI 6,243ms, Qwen 13,541ms입니다.
- 최종 [현재 3e82 실제 증빙](dev-02-evidence/etl-span-rank-canonical-enum-receipt.json)은 실행 `[private session reference omitted]`, OpenAI 6,399ms, Qwen 12,715ms입니다.
- 두 최종 요청에서 `gpt-6-luna` 및 `qwen3.7-plus` 모두 실제 HTTP 200 및 `verified`였습니다. 두 요청의 선택 및 인용에는 `DART-20230818000424-COVER [149,198)` 및 `DART-20230818000424-PLEDGE [672,708)` 합계 행이 포함됐습니다. 검증 스크립트는 ETL 규격의 원천 해시 및 원문 좌표, Neo4j lineage 및 Qwen의 해당 OpenAI 선택 범위 포함을 각각 대조했습니다. [로컬 재현 스크립트](dev-02-evidence/verify_span_release.py)
- 두 최종 실측은 이 질문과 두 스냅샷의 결과입니다. 오프라인 단위 및 회귀 39건을 통과했고, 별도 opt-in 2건은 해당 명령에서 제외했습니다. [1003.10~11](../../docs/adr/1003-etl-lineage-and-provider-grounding.md)

### DART 공개일 당일 표지 종단 확인

영풍제지 2023-08-18의 DART 표지 인용 질문을 현재 활성 ETL `3e82bb99f9cb…`의 실제 `POST /analyze`에서 실행했습니다. 실행 ID `[private session reference omitted]`의 AutoRAG, Neo4j, OpenAI, Qwen 단계가 모두 검증됐습니다. `gpt-6-luna` HTTP 200 / 5,344ms, `qwen3.7-plus` HTTP 200 / 13,120ms입니다. Qwen의 `evidence_ids` 선택에서 DART 표지 인용을 복원했고, 독립 검증기로 해당 OpenAI 선택과 Qwen 인용이 동일 DART 표지 범위에 연속 포함되는지 확인했습니다. 제품 오프셋은 원문 HTML의 공백 정규화 문자열에 대한 값입니다. 이전 태영건설 HTTP 응답은 사용자 보고대로 `unverified_output`이며 이 성공에 포함하지 않습니다. [공개 가능 증빙](dev-02-evidence/dart-publication-verified-receipt.json)

### 현재 활성 ETL의 신규 발행결과와 공개일 경계

현재 run `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`으로 신라젠 2019-03-21 기준 “2019년 3월 21일 증권 발행결과 공시의 제30회 전환사채 실제발행금액과 납입일은 무엇인가요?”를 로컬 `POST /analyze`로 다시 실행했습니다. 실행 ID `[private session reference omitted]`에서 실제 Neo4j `REPORTED_BOND_SETTLEMENT` 관계와 `DART-20190321901014-SETTLEMENT`를 확인했습니다. 원천 SHA, 원문 오프셋과 관계 출처, OpenAI 선택 구간, Qwen의 동일 ID 인용 범위를 각각 대조했습니다. AutoRAG와 Neo4j는 ok, gpt-6-luna와 qwen3.7-plus는 verified입니다. 모델 입력과 응답은 읽기 전용 관계 조회 이후에 처리합니다. [실행 증빙](dev-02-evidence/current-new-disclosure-receipt.json)

확대 스냅샷에는 이전 공개 문서가 있으므로 기존 3문서 대조의 카드 0건 조건을 그대로 적용할 수 없습니다. 확대 검사는 2023-08-17 응답에서 다음 날 DART 접수번호 `20230818000424`가 모든 결과 필드에서 제외됐는지 확인합니다. 새 회귀 테스트는 helper 추가 전에 ImportError로 실패했습니다. 추가 후 검증 12건 통과, live opt-in 2건 제외를 확인했습니다. 현재 스냅샷의 실제 API로 별도 실행한 공개일 전 검사는 1건 통과했습니다. 재현은 로컬 API 기동 후 `RISKGRAPH_GROUNDING_LIVE=1 RISKGRAPH_API_URL=http://127.0.0.1:18048 .venv/bin/python -m pytest -q tests/verification/test_release_grounding.py -k live_analyze_before_publication`입니다. [실행 로그](dev-02-evidence/broad-cutoff-live.log)

### 확대 데이터의 공급자 종단 게이트 시정

전체 실행 실패 원인은 2023-08-18 표지 질문에서 기존 테스트가 고정된 두 ID만 허용한 점입니다. 앞서 저장한 같은 질문 응답에서도 2023-08-10 금전대여와 2023-05-11 최대주주 신고가 적격 근거로 선택됐습니다. 이제 실제 API의 namespace와 run이 일치해야 하며, 추가 선택은 활성 ETL에서 원천 SHA 및 offset과 연속 원문, 공개일 경계를 검증해야 합니다. 고정 DART 표지와 담보표 범위 검증은 유지하고, 표지 질문은 표지 자체의 최대주주 문구 선택이 필요합니다. 이전 8월 31일 실제 응답의 담보표 합계와 Qwen 인용도 원시 DART 및 활성 ETL에 다시 대조했습니다. 새 테스트는 helper 추가 전 ImportError, 수정 후 오프라인 13건 및 실제 8000 API를 포함한 대상 파일 15건 통과입니다. 전체 CI는 이 재시험 범위 밖입니다. [실측 로그](dev-02-evidence/broad-grounding-live.log) [ADR 1003.13](../../docs/adr/1003-etl-lineage-and-provider-grounding.md)
