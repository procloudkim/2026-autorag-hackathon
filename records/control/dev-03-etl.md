State: RAW_ETL_VERIFIED

# DEV-03 원문 재구축 실행 인계

2026-12-10 15:29~15:33 KST, AX-BASE WSL. [CLI와 단일 계약](../../data/README-dev03-etl.md), [ADR 2006](../../docs/adr/2006-raw-filing-etl-and-lineage.md). 원본 5개 SHA-256을 핀으로 검사했습니다. 예전 load는 원문에서 발췌를 찾았지만 관계는 매니페스트를 읽었습니다. 새 rebuild는 이 파일을 읽지 않고 공식 원문의 구조, 날짜와 조건 문구에서 데이터와 관계를 재구성합니다.

| 검증 | 관측 결과 |
| --- | --- |
| 첫 정본 실행 | DuckDB 5 source / 3 document / 11 span / 11 entity / 4 event / 8 relation. Neo4j 34 노드, 8개 typed 관계가 생성됐습니다. 34에는 개체 외에 원문·문서·구간·사건 노드가 포함됩니다. |
| 두 번째 동일 실행 | DuckDB 전 테이블 신규 0, Neo4j 노드와 관계 신규 0. 스냅샷 `cc730fa906b3dc956216c7be9b86240e69f678b97fd3a426442b95e7bac7ec65`가 같았습니다. |
| 기준일·출처 | 세 문서 모두 공개 전일 0, 공개 당일 2-hop 1. 양쪽 간선의 인용 원문 URL, SHA, 정규화 페이지의 시작·끝 오프셋과 텍스트가 실제 DuckDB 구간과 일치했습니다. |
| 정식 핀에서 원문 변형 | DART 표지의 최대주주를 해당 없음으로 바꾼 사본은 SHA 불일치로 비영 종료했습니다. |
| 변형을 별도 테스트 핀으로 재등록 | source ID 다섯 개도 모두 변경했습니다. 별도 그래프에서 `HAS_MAJOR_SHAREHOLDER`만 소거되어 33 노드와 7관계가 남았습니다. 영풍제지 당일 2-hop은 0으로 바뀌고 신라젠과 태영건설은 각각 1을 유지했습니다. |
| 수기 관계 삭제 대조 | 이전 매니페스트의 관계를 모두 비운 임시 파일을 기존 CLI의 MANIFEST 변수에 넣고 별도 namespace에서 rebuild를 실행했습니다. 원문 기반 관계 집합은 정본과 동일한 8개입니다. 기존 제품 파일은 건드리지 않았습니다. |
| 신규 공시 | DART `20190321901014`의 공개 원문에서 발행 결과와 납입일을 추출했습니다. 별도 namespace에서 6 source / 4 document / 13 span / 11 entity / 5 event / 9 relation, Neo4j 39/9. `RG_ETL_REPORTED_BOND_SETTLEMENT`가 2019-03-20에는 0, 2019-03-21에는 1이었고 원문 범위 [68, 247), SHA `3df06e5265965fda451f0dcca7463f4c8de8dd776be62aa8aeadfa929ff5e45d`를 확인했습니다. [공식 DART 본문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20190321901014&dcmNo=6561425&eleId=0&offset=0&length=0&dtd=HTML) |
| 혼합 배치 | v2 as_of에서 위 실제 발행결과와 분기보고서 두 섹션을 함께 요청했습니다. 발행결과 1건은 parsed, 미지원 분기보고서 섹션 2개는 unsupported로 기록하고 배치 전체는 성공했습니다. after_cutoff 샘플은 excluded_after_cutoff로 격리하고 기본 8관계를 유지했습니다. |
| TDD | 원문 규칙 구현 전 red, 가상의 신규 회사명과 임의 source ID의 조건부 조항 삭제를 대조했습니다. 실제 DART 캡처에서 source ID를 바꾸거나 역할 문구를 변형하는 회귀 및 혼합 배치를 테스트했습니다. 마지막 담당 검증 23 passed, 실 API 선택 게이트 2 skipped였습니다. |

[로컬 실행 증거](../../eval/dev03/etl)는 제품 원문 코퍼스와 분리하고 Git에서 제외합니다. v2 카탈로그는 파일 행과 고유 공시가 다릅니다. 관측 시 as_of 49개의 캡처 행과 after_cutoff 10개의 캡처 행이 있었으며 일반 문서 적재의 중복 제거, 고유 공시 수, 검색 실측은 RAG-오케가 별도로 보고합니다.

RAG-coder가 수신한 실제 제품 /analyze 증거에서 새로운 ETL 스냅샷과 DART 그래프 경로가 확인됐습니다. 독립 원문 게이트가 OpenAI의 표지 및 계약 인용 두 건을 대조해 통과시켰습니다. Qwen은 해당 실행에서 unverified_output이어서 종단 인용 게이트는 통과로 처리하지 않았습니다. [제품 실측](dev-02-evidence/etl-grounding-live.json)

## 15:40 KST 운영 활성화와 실제 표 기반 확장

운영 활성 snapshot `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`의 출처 88 capture와 36 고유 문서가 조회됐습니다. typed 관계 176개 중 자료 연결은 158개, 의미관계는 18개입니다. 앞선 167개 중 자료 연결 158개를 뺀 9개에서 의미관계 9개가 추가됐습니다. 전체 176개를 위험 관계 수로 보고하지 않습니다.

| 공식 접수번호 | 원문 표 필드 | 구조화한 실제 값 | 정확한 정규화 인용 범위 |
| --- | --- | --- | --- |
| 20230530800498 | 채무자, 채권자, 채무보증금액(원), 결의일 | 삼계개발, 김해스톤제삼차, KRW 30,000,000,000, 2023-05-30 | [56, 371) |
| 20230627800287 | 채무자, 채권자, 채무보증금액(원), 결의일 | 진현홀딩스, 대구은행, KRW 50,000,000,000, 2023-06-27 | [56, 366) |
| 20230530800485 | 대여 상대, 대여금액(원), 결의일 | 삼계개발, KRW 29,000,000,000, 2023-05-30 | [41, 378) |
| 20230810800824 | 대여 상대, 대여금액(원), 결의일 | 대양금속, KRW 9,000,000,000, 2023-08-10 | [41, 375) |

공식 표의 같은 HTML table에 존재하는 라벨·값만 사용했습니다. 단위와 금액은 실행 중인 Neo4j typed edge에서 읽었고 해당 표 인용, 원문 SHA와 대조했습니다. 영풍제지 대여 공시의 [545, 674)에는 이 대여의 담보권 실행이 최대주주변경을 동반하지 않는다는 별도 설명이 있습니다. 해당 거래에만 완화 관계를 부여했습니다. 대여 및 보증 공시로 실제 대여 집행이나 보증 이행을 추정하지 않습니다.

네 공시만 더한 격리 실행은 9 source / 7 document / 20 span / 18 entity / 8 event / 17 relation, Neo4j 62/17이며 재실행 생성은 0/0입니다. 같은 표가 아닌 텍스트만 있을 때 관계가 생성되는 문제를 red로 확인했고, 실제 HTML table 필수화 후 green으로 검증했습니다. 이전 느린 lineage 조회는 스냅샷 복합 인덱스와 앞선 경로 제한으로 수정했습니다. broad 운영 데이터에서 영풍제지의 자료 연결과 위험 간선을 섞지 않고 주식담보·금전대여 의미경로를 먼저 반환했습니다.

OpenAI→Qwen의 제품 실제 수신 증거 중 DART 표지와 계약표 선택 인용이 연속 원문 범위에 포함되고 Qwen 인용이 동일 ID의 OpenAI 선택 범위에 포함됨을 독립 게이트에서 확인했습니다. 실행 ID `[private session reference omitted]`의 [실제 응답](dev-02-evidence/etl-final-eligible.json)과 [공개 전날 응답](dev-02-evidence/etl-final-before.json)을 재호출하지 않고 대조했습니다. 별도 [실행 ID [private session reference omitted] 응답](dev-02-evidence/etl-extended-new-disclosure.json)에는 신규 발행결과 공시가 사용됐습니다.

최종 담당 테스트 재실행은 32 passed, live opt-in 2 skipped였습니다. [OpenDART 로컬 연결](dev-03-dart-selection.md)은 별도 운영 승인 결과를 기다리는 단계입니다.
