# RiskGraph 개발자 가이드

WSL에서 공시 한 건을 받아 API의 인용 카드까지 추적하는 안내서입니다. 처음 실행할 때는 설치 가이드에서 로컬 API의 준비 상태를 확인하고, DB 예제에서 기준일을 하루씩 바꿔 보세요.

| 하고 싶은 일 | 시작할 문서 | 확인할 결과 |
| --- | --- | --- |
| 설치하고 서비스를 띄우기 | [기술 스택과 WSL 설치](stack-and-setup.md) | 사용 중인 버전, 설치 경로, 별도 준비가 필요한 구성, 로컬 기동과 점검 |
| 공시가 어떻게 저장되는지 보기 | [DB 설계와 조회 실습](database.md) | DuckDB ERD, 실제 제약, Neo4j 관계, 기준일 전후의 SQL과 Cypher 결과 |
| 화면 또는 다른 클라이언트 연결하기 | [HTTP API 계약](api.md) | 입력 제한, 준비 상태, 분석 유보, 카드 인용과 오류 처리 |
| 용어와 설계 근거 확인하기 | [용어집](../../GLOSSARY.md), [아키텍처](../../ARCHITECTURE.md), [ADR](../adr/) | 데이터 단위, 계층의 경계, 채택한 결정과 판단 근거 |

## 공시 한 건이 화면에 도달하는 경로

```mermaid
flowchart TD
    A["공식 공시와 보고서 원문"] --> B["원본 바이트 해시 대조, 문단과 표 파싱"]
    B --> C["DuckDB에 같은 스냅샷의 문서, 발췌, 관계 적재"]
    C --> D["Neo4j에 관계와 원천 식별자 투영"]
    C --> E["AutoRAG Lite에 검색용 발췌 색인"]
    Q["Streamlit에서 기업, 기준일, 질문 입력"] --> F["FastAPI 분석 서비스"]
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

새 데이터로 전체 경로를 검증하려면 루트 README의 독립 재구축 명령으로 별도 namespace에 적재하고, 영수증에서 인용 위치와 두 번째 실행의 생성 수를 확인하세요. 설치 확인, 정적 데모 페이지, 라이브 모델 호출은 각각 다른 것을 검증합니다. [재구축과 서비스 기동](../../README.md), [그래프 실측](../graph-etl-results.md), [평가 기준과 결과](../../EVALUATION.md)
