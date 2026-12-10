# RiskGraph

RiskGraph는 질문의 분석 기준일까지 공개된 금융 공시와 보고서를 탐색합니다. 기업과 기준일을 선택하면 원문 근거, 위험이 발생하는 조건, 반증과 확인할 수 없는 부분을 한 화면에서 검토할 수 있습니다.

| 사례 | 기본 분석 기준일 | 확인할 질문 |
| --- | --- | --- |
| 신라젠 | 2019-07-10 | 임상 무용성 평가와 전환사채 수익률은 어떤 조건으로 연결되는가? |
| 태영건설 | 2023-06-30 | PF 보증 부담과 이를 완화하는 근거는 무엇인가? |
| 영풍제지 / 대양금속 | 2023-08-31 | 최대주주의 주식담보계약은 지분에 어떤 조건부 영향을 줄 수 있는가? |

## 로컬 기동

저장소 루트에서 실행합니다. 검증 환경은 WSL Linux x86_64, Python 3.15.3, 프로젝트 잠금 파일에 명시된 CPU 패키지입니다. 새 환경의 Python 의존성은 `uv sync --locked`로 설치합니다. 기존 개발 환경에서는 아래 명령이 같은 `.venv`를 사용합니다.

1. 기준일 이내 DART 원문을 빈 출력 폴더에 재취득하고 제품 그래프를 다시 만듭니다. 준비된 로컬 Neo4j와 AutoRAG Lite가 필요합니다. Neo4j 인증 경로는 [Compose 구성](docker-compose.yml)에 있습니다. 실행 중인 `autorag-hackathon` 컨테이너는 이 checkout의 `corpus/`를 `/corpus`에 마운트해야 합니다. 원문 획득과 그래프 적재는 모델 키 없이 실행할 수 있습니다.

   ```bash
   .venv/bin/python -B data/filing-recipe/hydrate.py --output .scratch/dart-filings
   .venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch \
     --filings .scratch/dart-filings/as_of/document-inputs.jsonl
   ```

   첫 명령은 공식 접수 색인, 원문 바이트, 추출 텍스트의 지문을 대조합니다. 두 번째는 기본 KIND, 한국신용평가, DART 캡처를 취득하고 카탈로그의 원문을 파싱합니다. DuckDB 영속 테이블, Neo4j 스냅샷, 검색용 발췌 파일과 AutoRAG 인덱스를 만든 뒤 검증된 스냅샷을 서비스에 연결합니다. 성공 영수증은 `.scratch/dev03-etl/receipt.json`, 활성 버전과 읽기 전용 DuckDB 경로는 `.scratch/dev03-etl/active.json`입니다. 같은 인자로 다시 실행하면 같은 버전의 신규 노드와 관계가 0인지 영수증에서 확인할 수 있습니다. [공개 URL 및 SHA-256 재취득 레시피](data/filing-recipe/README.md)

2. API를 기동합니다. 대화형 API 명세는 로컬 `http://127.0.0.1:8000/docs`에서 열 수 있습니다.

   ```bash
   RES_OPTIONS="edns0 attempts:1 timeout:2" PYTHONPATH="$PWD/src" \
     .venv/bin/python -m uvicorn riskgraph.api:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
   ```

3. 별도 터미널에서 화면을 기동하고 `http://127.0.0.1:8501`을 엽니다. 기업, 기준일, 질문을 확인한 뒤 **근거 분석**을 누르세요.

   ```bash
   PYTHONPATH="$PWD/src" .venv/bin/python -m streamlit run src/riskgraph/ui.py \
     --server.address 127.0.0.1 --server.port 8501 --server.fileWatcherType none
   ```

### 화면에서 공시와 후속 질문 확인

1. **분석 기업**에 당시 기업명이나 DART 기업코드를 입력하세요. 예를 들어 `00141404`를 입력해 **영풍제지**를 선택하고 분석 기준일을 **2023-08-31**로 설정합니다. 카탈로그에 본문이 있는 신라젠, 태영건설, 영풍제지, 대양금속을 검색할 수 있습니다.
2. **근거 분석**을 누른 뒤 **공시 공개 시간선**을 확인합니다. 점은 실제 인용 문서의 공개일, 마름모는 선택한 분석 기준일입니다. **날짜별 공시와 근거 카드**에서 원문을 열거나 해당 카드의 두 단계 그래프로 이동합니다. 그래프의 각 관계를 펼치면 공개일, 공식 원문 위치와 인용문을 볼 수 있습니다. 거래일별 시세는 미적재 상태입니다.
3. 같은 결과의 **후속 질문**에 “그 담보계약의 담보주식 합계와 원문에서 확인되는 조건은 무엇인가요?”를 입력하세요. 같은 기업과 기준일에서 직전 질문과 함께 다시 검색합니다. **실행 기록 및 다운로드**에서 새 요청의 실행 ID를 확인합니다. RiskGraph가 제공하는 결과는 공시의 조건, 반증과 판단 유보입니다. 데모 등장인물의 투자 결정은 개인의 행동입니다.

화면 접속 확인은 [Streamlit 상태](http://127.0.0.1:8501/_stcore/health), 활성 ETL 원문과 창고를 읽을 수 있는지는 [API 준비 상태](http://127.0.0.1:8000/ready)에서 확인합니다. 준비 응답에 스냅샷 ID, 문서 수, 캡처 수가 표시됩니다. 모델 호출 검증은 개별 분석 영수증에 있습니다.

화면은 FastAPI의 `POST /analyze`를 호출하고, API는 `riskgraph.application.analysis.analyze(company, cutoff, question)`에 전달합니다. 날짜 형식은 `YYYY-MM-DD`입니다. 아래 요청은 화면과 같은 경로를 사용합니다.

```bash
curl --fail-with-body -sS http://127.0.0.1:8000/analyze \
  -H 'Content-Type: application/json' \
  -d '{"company":"신라젠","cutoff":"2019-07-10","question":"무용성 평가가 전환사채 상환 부담에 미치는 조건은?"}'
```

응답의 `cards`에는 원문 인용과 확인된 두 단계 경로가, `coverage`와 `warnings`에는 데이터 범위와 실행 제약이 담깁니다. 화면은 같은 ETL 실행의 관계, 원문 URL, 공개일, 정규화 문자 구간과 SHA-256을 대조해 표시합니다. 출처 경로는 DART에 연결된 기업, 문서, 원문 구간을 나타냅니다. 위험 경로는 공시의 조건이나 계약에서 추출한 관계입니다. 영풍제지 사례에서는 담보계약이 존재한다는 사실과 실제 담보 실행 여부를 구분합니다.

**실행 증빙.** 화면의 **실행 기록 및 다운로드**에서 요청 ID, 적재 버전, UTC 시작 시각, AutoRAG 검색 방식과 지연, OpenAI 원문 선택 및 Qwen 상태를 확인하고 같은 요청의 JSON을 저장할 수 있습니다. 다른 실행은 새 ID를 받습니다. AutoRAG Lite에서 확인한 검색 방식은 `minsync-bm25`입니다. 현재 분석 요청의 CPU 임베딩 사용 상태는 `not_used`입니다. [증빙 필드 계약](docs/dev02-execution-evidence.md)

OpenAI `gpt-6-luna`는 공개 공시 구간을 선택합니다. 앱은 선택된 ID와 원문의 문자 범위를 검증하고, 행사 모델 `qwen3.7-plus`가 선택한 근거를 재확인해 표시합니다. 검증된 구간이 없으면 생성을 유보합니다. 제출관리의 내레이션 도구 `qwen3-tts-flash`와 음성 `Serena`는 별도 영상 작업에 속합니다.

Qwen 인증은 팀원이 본인 WSL 터미널에서 `environment/qwen-setup`으로 등록합니다. `coverage.qwen.call`이 비어 있으면 호출 기록이 없습니다. 호출 시각과 지연, HTTP 상태, 요청 및 응답 모델을 확인할 수 있고 원문과 대조한 생성 인용만 결과에 표시합니다. 이 경로의 용도는 행사 Qwen 텍스트 생성입니다.

## 원문 범위와 기준일

DART 기준일 이내 34개 접수번호에서 본문 및 섹션 49개를 취득했습니다. 기본 자료를 통합한 DuckDB의 문서 ID는 36개입니다. 신라젠 제30회 전환사채 발행결정은 KIND와 DART에 함께 있어 독립 발행물 분모는 보수적으로 35건으로 집계합니다. 목표 범위는 독립 원문 30~60건입니다. DART 기준일 이후 자료 9개는 검사용 별도 파티션에 보관합니다. 영풍제지는 당시 이름과 DART 기업코드 `00141404`로 연결하고, 취득 시 뷰어의 표시 이름 ‘블루산업개발’은 별도 필드에 보존합니다.

| 검증 대상 | 확인 위치 |
| --- | --- |
| 원천 문서별 의미 관계와 출처 전용 분류, 실제 제품 요청 | [그래프 ETL 실측](docs/graph-etl-results.md) |
| DART 공시 명세 | [공개 원문 목록](data/filing-recipe/source-catalog.jsonl) |
| 원문 지문과 위치, 증분 처리 | [ETL 설계 결정](docs/adr/2006-raw-filing-etl-and-lineage.md) |
| 원문과 두 모델의 인용 검증 | [제품 조회 계약](docs/adr/1003-etl-lineage-and-provider-grounding.md) |

## 재현

```bash
.venv/bin/python -B -m pytest -q tests/integration/test_api.py tests/integration/test_ui.py
RISKGRAPH_LIVE_E2E=1 .venv/bin/python -B -m pytest -q tests/integration/test_live_analysis.py
RISKGRAPH_ETL_RAW=.scratch/dev03-etl/raw \
RISKGRAPH_FILING_CATALOG=.scratch/dart-filings/as_of/document-inputs.jsonl \
  .venv/bin/python -B -m pytest -q tests/integration/test_etl_sources.py tests/integration/test_serving_etl.py
```

첫 명령은 입력 검증과 화면 동작을 격리해 검사합니다. 두 번째 명령은 기동 중인 API에 세 사례와 첫 공시 하루 전 질의를 보냅니다. 마지막 명령은 원문 이름 및 내용 변형, 공개일 근거, 전체 문서의 기업코드와 이후 문서 격리를 확인합니다. 서비스 주소를 바꿀 때는 UI와 실제 E2E에 같은 `RISKGRAPH_API_URL`을 설정합니다. [제품 명세](PRD.md), [설치 및 환경 실측](docs/implementation-readiness.md)

## 기술 문서

[시스템 아키텍처](ARCHITECTURE.md) | [개체와 관계](ONTOLOGY.md) | [데이터 명세](DATA_MANIFEST.md) | [평가 방법과 결과](EVALUATION.md)
