# 시스템 아키텍처

RiskGraph는 사용자가 고른 기업과 기준일에 공개돼 있던 공시에서 계약 조건과 재무 부담의 연결을 찾습니다. 각 카드의 인용과 원문 링크에서 공식 문서의 날짜, 쪽이나 항목, 인용 구간을 확인할 수 있어요. 운영 스냅숏은 `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`입니다. 2026년 12월 10일에 확인했습니다.

## 원문에서 화면까지

| 단계 | 실제 처리 | 확인 지점 |
| --- | --- | --- |
| 공식 문서 취득 | KIND, 한국신용평가, DART의 발행물과 뷰어를 받아 SHA-256을 대조합니다. 공개 카탈로그에는 공식 URL, 접수번호, 날짜, 본문 및 텍스트 지문을 둬요. | [재취득 도구](data/filing-recipe/hydrate.py), [기본 캡처](data/dev03-sources.json) |
| 문서 해석 | HTML 표와 본문, PDF 페이지를 정규화합니다. 지원 서식은 발행 주체, 금액, 날짜, 조건과 상대방을 파싱해요. 일반 공시는 본문 구간과 발행 출처를 보존합니다. | [서식별 파서](db/scripts/dev03_etl.py), [일반 공시 적재](db/scripts/filing_catalog.py) |
| 영속 저장 | DuckDB의 트랜잭션에 원천, 문서, 인용, 개체, 사건, 관계를 저장합니다. 같은 실행의 행을 읽어 Neo4j에 개체와 방향성 관계를 투영해요. | [DuckDB 스키마](db/duckdb/migrations/dev03_etl_001_staging.sql), [Neo4j 투영](db/neo4j/queries/dev03_etl_edges.cypher) |
| 검색 준비 | 스냅숏별 읽기 전용 DuckDB와 발췌 파일을 만들고, AutoRAG Lite의 MinSync 새로고침 성공을 확인한 뒤 활성 포인터를 교체합니다. | [재구축 코드](db/scripts/dev03_etl.py) |
| 요청 시 검색 | Streamlit 폼이 FastAPI의 `POST /analyze`를 호출해요. 기업과 공개일로 후보를 정한 뒤 활성 스냅숏에서 `minsync-bm25` 결과를 걸러냅니다. Neo4j의 두 간선이 모두 허용된 시점과 원문에 속하는 경로를 찾습니다. | [API](src/riskgraph/api.py), [조회 어댑터](src/riskgraph/adapters/analysis_runtime.py), [경로 조건](db/neo4j/queries/dev03_etl_paths.cypher) |
| 인용 및 화면 | 카드의 두 간선을 창고와 맞추고, 각 근거를 원본 해시와 정규화 텍스트 구간으로 검증합니다. OpenAI가 선택한 연속 인용이 확인되면 Qwen에 근거를 전달해요. 화면은 원문, 관계 경로, 완화 근거와 공급자 실행 상태를 보여줍니다. | [응답 조립](src/riskgraph/application/analysis.py), [화면](src/riskgraph/ui.py) |

## 실패와 재시도

재구축 입력에는 원천별 SHA-256 핀이 있습니다. 필수 캡처가 달라지면 완료 처리가 중단되고, 자체 서식 파서가 지원하지 않는 추가 문서는 처리 상태가 남아요. 같은 자료를 다시 적재한 독립 실행에서 새로운 DuckDB 행과 Neo4j 노드, 관계는 모두 0개였습니다. DuckDB 커밋 직후 Bolt 연결 오류를 주입한 3문서 실험에서는 미완료 실행의 그래프가 0개였고, 재시도로 34노드와 8관계를 복구했습니다.

조회 시 두 간선의 공개일, 원천, 인용 위치 또는 실행 식별자가 맞지 않으면 해당 경로를 유보합니다. 근거가 없는 기준일에는 모델을 호출하지 않아요. 실제 3문서 장애 실험과 36문서 화면 검증의 분모는 [평가 기록](EVALUATION.md)에 정리했습니다. 재취득부터 로컬 API와 화면 기동까지의 명령은 [실행 안내](README.md)에 있습니다.
