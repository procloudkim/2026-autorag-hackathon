# 개체와 관계

RiskGraph에서 관계는 한 문서의 특정 구간이 뒷받침하는 방향성 주장입니다. 예를 들어 태영건설이 PF 신용보강을 제공한 사실과 조건에 따른 상환 부담 가능성은 각각의 간선으로 표시해요. 공시에 적힌 발행 결정, 실제 납입, 담보 설정, 담보권 실행은 구별합니다. 담보권 실행이 확인되지 않은 지분 이전은 확정 사건으로 표시할 수 없습니다.

## 저장 단위

| DuckDB 테이블 | 식별자 | 의미 |
| --- | --- | --- |
| `source` | `source_id` | 원문 URL, 파일 이름, 바이트 SHA-256을 담은 캡처입니다. |
| `document` | `document_id` | 하나의 발행물입니다. 공개일은 그 날짜를 확인한 원문 구간과 연결해요. |
| `span` | `span_id` | 캡처의 PDF 쪽 또는 HTML 항목, 정규화 텍스트의 시작 포함 및 끝 제외 문자 위치, 인용문, 페이지 해시를 기록합니다. |
| `entity` | `entity_id` | 회사, 계약이나 금융 사건, 조건, 출처 문서나 본문 항목처럼 간선이 연결할 대상을 식별해요. |
| `event` | `event_id` | 발행결정, 납입, 보증결정, 대여결정, 신용평가, 보유보고 의무, 주식담보 공시, 공시 목록 등록 등 문서에 나타난 사건입니다. |
| `relation` | `relation_id` | 출발 개체, 도착 개체, 관계 종류, 근거 구간과 주장 성격 `stance`를 보존해요. |

모든 행은 `namespace`와 `snapshot`으로 구분합니다. Neo4j 관계 타입은 아래 코드에 `RG_ETL_`를 붙이며, 원천 `evidence_id`, 발행일, 문서 ID를 함께 저장해요. 보증과 대여 결정에서는 파싱한 금액과 통화, 해당 금액의 항목도 연결합니다. [스키마](db/duckdb/migrations/dev03_etl_001_staging.sql), [관계 저장](db/neo4j/queries/dev03_etl_edges.cypher)

## 운영 스냅숏의 관계 176개

| 범위 | 관계 종류 | 개수 |
| --- | --- | ---: |
| 사채 발행과 납입 | `ANNOUNCED_BOND_ISSUANCE`, `REPORTED_BOND_SETTLEMENT` | 2 |
| 수익률 발동과 완화 | `YIELD_CONDITIONED_ON`, `POSITIVE_RESULT_PRESERVES_YIELD` | 2 |
| PF 보증과 완화 | `PROVIDES_GUARANTEE`, `MAY_TRANSFER_REPAYMENT_BURDEN`, `HAS_LIQUIDITY_MITIGATION` | 3 |
| 주주와 주식담보 | `HAS_MAJOR_SHAREHOLDER`, `PLEDGES_SHARES` | 2 |
| 채무보증 결정과 채권자 | `ANNOUNCED_DEBT_GUARANTEE`, `NAMED_GUARANTEE_CREDITOR` | 4 |
| 금전대여 결정, 차입 상대와 경영권 조건 | `ANNOUNCED_LOAN_DECISION`, `NAMES_LOAN_BORROWER`, `DISCLOSES_NO_CONTROL_CHANGE_FOR_THIS_LOAN` | 5 |
| 발행사에서 공시로 | `FILED_DISCLOSURE` | 34 |
| 문서에서 검색 가능한 구간으로 | `HAS_SOURCE_SECTION` | 124 |

금융 의미 관계는 **8문서의 18개**, 출처 관계는 **158개**입니다. 동일 기업, 동일 근거라도 간선 두 개가 한 인용을 공유할 수 있어요. `risk`는 위험이나 조건을 기술하고 `mitigation`은 완화 또는 반증을 가리킵니다. `provenance`는 어느 문서와 구간에서 읽을 수 있는지를 표시합니다. 조회는 같은 성격의 위험 경로와 출처 경로를 분리하고 위험 경로를 먼저 반환해요. [두 단계 조회 조건](db/neo4j/queries/dev03_etl_paths.cypher), [화면 검증 결과](EVALUATION.md)
