# RiskGraph 개발자 가이드

영풍제지의 최대주주 담보계약 공시는 2023년 8월 18일에 공개됐습니다. WSL 워크스페이스에서 기준일을 8월 17일과 18일로 바꿔 보세요. 17일에도 이전 공시는 나오고, 해당 담보계약 공시는 18일부터 조회됩니다. 이 가이드는 그 차이를 만든 원문, 저장소, 검색 및 화면 코드를 연결해요.

| 하고 싶은 일 | 시작할 문서 | 확인할 결과 |
| --- | --- | --- |
| 사례 화면이나 스크리너 열기 | [WSL 리서치 워크스페이스](../workspace.md) | 기업 탐색, 사례 라이브러리, 검증 기업 및 시장 공시 목록 스크리너 |
| 설치하고 서비스를 띄우기 | [기술 스택과 WSL 설치](stack-and-setup.md) | 사용 중인 버전, 설치 경로, 별도 준비가 필요한 구성, 로컬 기동과 점검 |
| 공시가 어떻게 저장되는지 보기 | [DB 설계와 조회 실습](database.md) | DuckDB ERD, 실제 제약, Neo4j 관계, 기준일 전후의 SQL과 Cypher 결과 |
| 화면 또는 다른 클라이언트 연결하기 | [HTTP API 계약](api.md) | 입력 제한, 준비 상태, 분석 유보, 카드 인용과 오류 처리 |
| 용어와 설계 근거 확인하기 | [용어집](../../GLOSSARY.md), [아키텍처](../../ARCHITECTURE.md), [ADR](../adr/) | 데이터 단위, 계층의 경계, 채택한 결정과 판단 근거 |

## 어떤 화면을 실행할까요?

| 화면 | 진입점 | 할 수 있는 일 |
| --- | --- | --- |
| 공시 이력 조회 | [Vercel 공개 페이지](https://riskgraph-history.vercel.app/) | 서버 없이 기업별 공시 이력과 원문 링크를 봅니다. 웹에서 질문을 받던 공개 앱은 2026-12-23에 [중단](../adr/4005-public-release.md)했어요. |
| WSL 리서치 워크스페이스 | `http://127.0.0.1:8600` | React와 FastAPI를 한 프로세스로 실행합니다. 기업 탐색, 스크리너, 사례 라이브러리는 모델 호출 없이 조회하고, **질문**을 제출하면 같은 분석 유스케이스를 실행해요. |
| WSL 근거 분석 화면 | `http://127.0.0.1:8501` | Streamlit에서 분석, 조건과 반증, 후속 질문, 실행 영수증을 확인합니다. 별도 FastAPI의 기본 주소는 `http://127.0.0.1:8000`이에요. |

WSL에서는 먼저 잠근 Python 환경, Neo4j와 AutoRAG Lite를 준비하고 원문을 적재합니다. 두 로컬 화면은 필요에 따라 개별 기동할 수 있어요. 서비스 준비 상태, 독립 재구축과 검증 명령은 [설치 및 기동 가이드](stack-and-setup.md)에 있습니다.

## 어떤 기업과 날짜로 확인할까요?

| 사례와 기본 기준일 | 재현할 질문 또는 동작 |
| --- | --- |
| 신라젠, 2019-07-10 | 펙사벡 임상 무용성 평가가 제30회 전환사채 조건에 미치는 영향을 확인합니다. 발행결과 공시의 실제발행금액과 납입일은 2019-03-21 기준일로 조회해요. |
| 태영건설, 2023-06-30 | 착공이나 분양이 지연되면 PF 보증 부담이 어떻게 달라지는지, 부담을 완화하는 자료는 무엇인지 물어보세요. |
| 영풍제지, 2023-08-31 | 사례 라이브러리에서 영풍제지의 **유사 활동 스크리닝**을 열어 일치 공시와 접수일을 확인합니다. 기업 탐색에서는 최대주주 대양금속의 담보 조건을 질문해요. |

대표 사례는 세 개이고, 근거 본문을 탐색할 수 있는 기업은 대양금속을 포함한 네 곳입니다. 시장 범위 스크리너는 2023-08-18~08-31 유가증권과 코스닥 858개사의 공시 목록 1,972건에서 제목과 접수일로 활동 유형을 분류해요. 주가 시계열과 시장 전체 기업의 공시 본문은 이 데이터에 들어 있지 않습니다. [데이터 범위와 스크리너](../workspace.md)

## 공시 한 건이 화면에 도달하는 경로

```mermaid
flowchart TD
    A["공식 공시와 보고서 원문"] --> B["원본 바이트 해시 대조, 문단과 표 파싱"]
    B --> C["DuckDB에 같은 스냅샷의 문서, 발췌, 관계 적재"]
    C --> D["Neo4j에 관계와 원천 식별자 투영"]
    C --> E["AutoRAG Lite에 검색용 발췌 색인"]
    Q["기업, 기준일, 질문 입력"] --> F["FastAPI에서 같은 분석 유스케이스 호출"]
    C --> F
    E --> F
    D --> F
    F --> K["원문과 그래프로 근거 카드 구성"]
    K --> I["화면에서 카드와 공시 원문 확인"]
    K --> G["OpenAI가 고른 구간을 원문과 대조"]
    G --> H["Qwen 응답의 인용 검증"]
    H -->|검증된 생성 인용 추가| I
    F --> J["적격 근거가 없으면 판단 유보"]
```

신라젠의 2019-03-21 발행결과 공시는 같은 경로를 따라가 볼 수 있는 사례예요. 저장된 실행에서 AutoRAG 검색 방식은 `minsync-bm25`였고, 검증된 응답은 공시의 실제발행금액 110,000,000,000원과 납입일 2019-03-21을 가리킵니다. 영수증의 `source`와 `claim`에서 근거 ID와 인용을 대조하고 `source_url`로 원문을 열어 보세요. 기준일을 03-18로 앞당긴 API 예제에서는 적격 근거가 0건입니다. [실제 화면과 모델 호출 영수증](../evidence/shillajen-model-citations.json), [API 재현 예제](api.md)

## 변경할 코드와 먼저 실행할 테스트

| 변경 범위 | 실제 구현 | 첫 회귀 테스트 |
| --- | --- | --- |
| 원문 수집, 공시 선택, 정규화 | [자료 레시피](../../data/filing-recipe/), [공시 선택](../../db/scripts/dev03_dart_selection.py), [ETL](../../db/scripts/dev03_etl.py), [재구축 명령](../../db/scripts/dev03_evidence.py) | [공시 표본](../../db/scripts/test_dev03_public_filings.py), [기준일 경계](../../db/scripts/test_dev03_as_of.py) |
| 테이블, 관계 또는 조회 조건 | [DuckDB 마이그레이션](../../db/duckdb/migrations/), [SQL 쿼리](../../db/duckdb/queries/), [Neo4j 마이그레이션](../../db/neo4j/migrations/), [Cypher 쿼리](../../db/neo4j/queries/) | [ETL 단위 테스트](../../db/scripts/test_dev03_etl.py), [창고와 그래프 정합성](../../tests/integration/test_serving_etl.py) |
| 기준일, 인용 검증, 답변 유보 규칙 | [분석 유스케이스와 포트](../../src/riskgraph/application/analysis.py), [외부 서비스 어댑터](../../src/riskgraph/adapters/) | [분석 유스케이스](../../tests/unit/test_analysis.py), [OpenAI](../../tests/unit/test_openai_extraction.py), [Qwen](../../tests/unit/test_qwen_trace.py) |
| 워크스페이스 탐색과 스크리너 | [React 탭](../../frontend/src/tabs/), [워크스페이스 API](../../src/riskgraph/workspace_api.py) | [워크스페이스 계약](../../tests/integration/test_workspace_api.py), [공시 활동 분류](../../tests/unit/test_disclosure_patterns.py) |
| HTTP 계약, 화면 입력과 근거 카드 | [FastAPI](../../src/riskgraph/api.py), [Streamlit](../../src/riskgraph/ui.py), [결과 표시](../../src/riskgraph/presentation.py) | [API 계약](../../tests/integration/test_api.py), [화면](../../tests/integration/test_ui.py) |

단위별로 변경할 동작을 공개 진입점의 실패 테스트로 먼저 표현하세요. 필요한 만큼 구현해 테스트를 통과시킨 다음, 같은 테스트를 유지하며 정리합니다. 예를 들어 기준일을 바꾼다면 전날과 당일의 두 결과를 고정하세요. 공시의 출처 연결과 기업 간 위험 관계가 서로 뒤바뀌는 경우도 점검합니다. 저장소 루트에서 아래 명령은 외부 모델 호출 없이 실행할 수 있어요.

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q tests/unit/test_analysis.py tests/integration/test_api.py
```

분석 규칙은 유스케이스에, Docker, DB, HTTP와 모델의 입출력은 어댑터에 둡니다. SQL과 Cypher는 위 DB별 폴더에서 버전 관리하고 입력은 파라미터로 전달하세요. 원문을 추가할 때는 발행일, 해시, 인용 위치를 함께 보관합니다. 키 파일은 WSL 사용자 영역에 두고 예시 응답이나 실행 로그에는 자격 증명을 담지 않습니다. [원문 명세](../../DATA_MANIFEST.md), [원천 계보와 모델 근거 결정](../adr/1003-etl-lineage-and-provider-grounding.md)

## 변경 인계와 재현

시작 전에 담당 범위의 ADR과 공통 작업 지침을 읽어요. 명세는 `.scratch/<기능>/spec.md`, 이슈는 같은 기능의 `issues/` 아래에 기록합니다. 결정이 생기면 소유 ADR에 채택 이유, 영향과 검증 근거를 연결하고, 구현 후 Windows 감사자가 같은 입력으로 결과를 재확인할 수 있도록 명령, 기대값, 관측값을 함께 인계합니다. [작업자 지침](../../AGENTS.md), [이슈 관리](../agents/issue-tracker.md), [분류 라벨](../agents/triage-labels.md), [의사결정과 사후 감사](../agents/decision-audit.md)

이미 기동한 개발 환경에서는 아래 명령으로 활성 환경의 재구축 영수증을 감사할 수 있어요. 테스트는 보존한 원본에서 인용문을 다시 자르고, DuckDB 관계와 Neo4j 간선을 대조합니다. 2026-12-10 WSL에서 위 단위 및 API 테스트 18개와 이 영수증 검증 1개가 각각 통과했습니다.

```bash
RISKGRAPH_REBUILD_RECEIPT=.scratch/dev03-etl/receipt.json \
  PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/integration/test_rebuild_receipt.py
```

새 데이터로 전체 경로를 검증하려면 설치 가이드의 독립 재구축 명령으로 별도 namespace에 적재하고, 영수증에서 인용 위치와 두 번째 실행의 생성 수를 확인하세요. 세 질문의 검색 비교는 평가 문서에서 같은 기준일과 인용 예산으로 재현합니다. [재구축과 서비스 기동](stack-and-setup.md), [그래프 실측](../graph-etl-results.md), [평가 기준과 결과](../../EVALUATION.md)
