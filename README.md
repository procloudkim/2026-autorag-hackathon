# RiskGraph

[한국어 제품 데모 (2분 34초)](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c)에서 공시의 담보 조건, AutoRAG 검색, Qwen 인용과 WSL 사례 라이브러리 및 스크리너를 실제 화면으로 확인할 수 있습니다. [편집 기록과 근거](docs/evidence/campaign/edit.md)

RiskGraph는 질문의 분석 기준일까지 공개된 금융 공시와 보고서를 탐색합니다. 기업과 기준일을 선택하면 원문 근거, 위험이 발생하는 조건, 반증과 확인할 수 없는 부분을 한 화면에서 검토할 수 있습니다.

**[공개 앱에서 기업 분석 시작](https://riskgraph-live.vercel.app/)**. 기업과 기준일을 선택하고 질문을 제출하세요. Vercel이 요청을 접수하고 WSL의 실제 분석 API가 원문과 그래프를 조회합니다. 분석 서버가 켜져 있어야 응답합니다. 운영 절차는 개발 루트의 `deploy/README.md`에 있습니다.

개발을 시작하려면 [개발자 가이드](docs/development/README.md)에서 [기술 스택과 설치](docs/development/stack-and-setup.md), [DB 설계와 조회 예제](docs/development/database.md), [HTTP API 계약](docs/development/api.md), [용어집](GLOSSARY.md)을 확인하세요.

| 사례 | 기본 분석 기준일 | 확인할 질문 |
| --- | --- | --- |
| 신라젠 | 2019-07-10 | 임상 무용성 평가와 전환사채 수익률은 어떤 조건으로 연결되는가? |
| 태영건설 | 2023-06-30 | PF 보증 부담과 이를 완화하는 근거는 무엇인가? |
| 영풍제지 / 대양금속 | 2023-08-31 | 최대주주의 주식담보계약은 지분에 어떤 조건부 영향을 줄 수 있는가? |

## 로컬 기동

저장소 루트에서 실행합니다. 검증 환경은 WSL Linux x86_64, Python 3.15.3, 프로젝트 잠금 파일에 명시된 CPU 패키지입니다. 새 환경의 Python 의존성은 `uv sync --locked`로 설치합니다. 기존 개발 환경에서는 아래 명령이 같은 `.venv`를 사용합니다.

1. 기준일 이내 DART 원문을 빈 출력 폴더에 재취득하고 제품 그래프를 다시 만듭니다. 준비된 로컬 Neo4j와 AutoRAG Lite가 필요합니다. Neo4j 인증 경로는 [Compose 구성](docker-compose.yml)에 있습니다. 실행 중인 `autorag-hackathon` 컨테이너는 이 checkout의 `corpus/`를 `/corpus`에 마운트해야 합니다. 원문 획득과 그래프 적재는 모델 키 없이 실행할 수 있습니다.

   ```bash
   .venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --public-filings \
     --as-of '신라젠=2019-07-10' --as-of '태영건설=2023-06-30' --as-of '영풍제지=2023-08-31'
   ```

   한 명령에서 공식 DART 카탈로그의 기준일 이내 공시와 기본 KIND, 한국신용평가, DART 원문을 취득합니다. 원문 SHA-256을 대조하고 서식의 표, 문단과 날짜를 파싱해 DuckDB의 원천, 문서, 발췌, 개체, 사건, 관계 테이블에 넣습니다. 같은 버전을 Neo4j에 적재하고 요청한 기업별 기준일로 두 단계 경로와 원문 위치를 조회합니다. 제품 namespace는 검색용 발췌와 AutoRAG 인덱스 검증까지 마친 뒤 활성화됩니다. 성공 영수증은 `.scratch/dev03-etl/receipt.json`, 활성 포인터는 `.scratch/dev03-etl/active.json`입니다. 영수증의 `as_of`는 질의별 경로 수와 인용, `lineage_path`는 전체 관계의 원문 위치를 제공합니다.

   **원본 보존을 위한 독립 재현**은 아래 명령으로 실행할 수 있습니다. 처음에는 새로운 namespace와 비어 있는 작업 폴더를 선택하고, 두 번째에는 같은 명령을 반복하세요.

   ```bash
   .venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --public-filings \
     --namespace riskgraph-local-audit --work-dir .scratch/riskgraph-local-audit \
     --as-of '신라젠=2019-07-10' --as-of '태영건설=2023-06-30' \
     --as-of '영풍제지=2023-08-31' --as-of '신라젠=2019-03-18'
   RISKGRAPH_REBUILD_RECEIPT=.scratch/riskgraph-local-audit/receipt.json \
     .venv/bin/python -B -m pytest -q tests/integration/test_rebuild_receipt.py
   ```

   첫 명령의 `duckdb.created`, `neo4j.created`가 같은 입력으로 재실행했을 때 모두 0인지 확인합니다. 두 번째 명령은 영속 staging, 실제 Neo4j, 보존한 원문 바이트를 독립 대조합니다. 원천 지문 불일치는 종료 코드 1과 JSON 실패 보고로 확인합니다. 수기 `data/manifest.jsonl`을 사용하는 과거 `load` 명령은 이 재구축 경로에 포함되지 않습니다. [실측 및 반례](docs/graph-etl-results.md)

   기존 수집·적재 분리 절차도 지원합니다. `.venv/bin/python -B data/filing-recipe/hydrate.py --output .scratch/dart-filings`를 실행한 뒤 `--public-filings` 자리에 `--filings .scratch/dart-filings/as_of/document-inputs.jsonl`을 전달합니다. [공개 취득 레시피](data/filing-recipe/README.md)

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

## 두 모델의 실제 공시 인용

**2026-12-10 16:05 KST 실측.** Windows Chrome에서 신라젠을 선택하고 기준일을 **2019-03-21**로 설정한 뒤 “2019년 3월 21일 증권 발행결과 공시의 제30회 전환사채 실제발행금액과 납입일은 무엇인가요?”라고 질문했습니다. **실행 기록 및 다운로드**를 열면 같은 요청의 모델 ID, 용도, 인용문과 공시 원문 링크를 볼 수 있습니다.

| 실제 응답 모델 | 이 요청에서 수행한 작업 | 서비스 호출 |
| --- | --- | --- |
| OpenAI `gpt-6-luna` | AutoRAG 검색과 그래프 조회로 찾은 공시에서 구간 4개를 선택. 앱이 선택한 구간을 원천 문자 위치에 대조 | HTTP 200, 6.230초 |
| 행사 Qwen `qwen3.7-plus` | OpenAI가 선택해 검증된 구간 중 발행결과 공시의 근거를 답변 인용으로 선택 | HTTP 200, 8.334초 |

두 모델이 같은 공시에서 가리킨 구절은 **“실제발행금액(원) 110,000,000,000 납입일 2019-03-21”**입니다. 독립 검증에서 공식 원문 2개를 다시 받아 파일 SHA-256과 선택된 네 구간의 문자열을 확인했습니다. 화면의 링크로 공시 본문이 열렸고, 정규화된 원문의 문자 구간 `[124, 247)`이 화면과 영수증의 인용문 전체에 일치했습니다. 실행 ID는 `b81cee35-daae-4e7f-9999-f1a9e81af311`입니다. [DART 증권 발행결과 원문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20190321901014&dcmNo=6561425&eleId=0&offset=0&length=0&dtd=HTML), [같은 요청의 화면 및 서비스 검증 기록](docs/evidence/shillajen-model-citations.json)

15:11 KST의 키 미등록은 등록 전 관측입니다. 위 상태는 실제 분석 요청의 호출 및 인용 검증 결과입니다. 행사 모델의 인증 사전점검과 제품 요청별 결과는 구분합니다. 광고형 제출 영상의 한국어 내레이션은 행사 Qwen 음성 API `qwen3-tts-flash`의 여성 음성 `Serena`로 합성했습니다. 제품 분석에 사용한 모델은 `qwen3.7-plus`와 `gpt-6-luna`입니다. 광고 도입 장면은 생성 이미지로 연출했으며 공시 원문과 제품 장면은 실제 촬영분입니다.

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
RISKGRAPH_FILING_CATALOG=.scratch/dev03-etl/public-filings/as_of/document-inputs.jsonl \
  .venv/bin/python -B -m pytest -q tests/integration/test_etl_sources.py tests/integration/test_serving_etl.py
```

첫 명령은 입력 검증과 화면 동작을 격리해 검사합니다. 두 번째 명령은 기동 중인 API에 세 사례와 첫 공시 하루 전 질의를 보냅니다. 마지막 명령은 원문 이름 및 내용 변형, 공개일 근거, 전체 문서의 기업코드와 이후 문서 격리를 확인합니다. 서비스 주소를 바꿀 때는 UI와 실제 E2E에 같은 `RISKGRAPH_API_URL`을 설정합니다. [제품 명세](PRD.md), [설치 및 환경 실측](docs/implementation-readiness.md)

## 리서치 워크스페이스

기업 탐색, 패턴 스크리너, 사례 라이브러리를 한 화면에서 쓰는 React 화면입니다. 위 API와 같은 활성 스냅숏을 읽고 모든 조회에 분석 기준일을 적용해요. 질문 분석은 같은 `analyze` 경로를 호출하고 AutoRAG, OpenAI, Qwen의 실행 증빙을 결과 위에 표시합니다.

```bash
RES_OPTIONS="edns0 attempts:1 timeout:2" PYTHONPATH="$PWD/src" \
  .venv/bin/python -m uvicorn riskgraph.workspace_api:app --host 127.0.0.1 --port 8600
```

`http://127.0.0.1:8600`을 엽니다. 빌드된 화면이 `frontend/dist`에 들어 있어 Node 없이 열립니다. 화면을 고친 뒤에는 `(cd frontend && npm ci && npm run build)`로 다시 빌드하세요. 스크리너는 검증 기업 네 곳과 시장 전체 범위를 지원합니다. 시장 전체 범위는 2023-08-18부터 2023-08-31까지 유가증권과 코스닥 858개사의 OpenDART 공시 목록 1,972건을 제목과 접수일로 분류해요. 일치 수는 공시 제목 기준의 결정론적 분류이며 위험 확률이 아닙니다. 검증된 시세 데이터는 아직 없어 주가 차트는 제공하지 않아요. [화면 구성, API 계약과 한계](docs/workspace.md)

## 기술 문서

[시스템 아키텍처](ARCHITECTURE.md) | [개체와 관계](ONTOLOGY.md) | [데이터 명세](DATA_MANIFEST.md) | [평가 방법과 결과](EVALUATION.md)
