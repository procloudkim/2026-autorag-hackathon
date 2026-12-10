# DuckDB와 Neo4j 상세 설계

DuckDB가 원문 구간과 추출 결과를 보존하고, Neo4j가 같은 버전의 개체 사이에서 두 단계 경로를 찾습니다. 2026년 12월 10일 16시 24분 KST, `dev03-etl-v1`의 활성 스냅숏 `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`에서 아래 구조와 조회 결과를 확인했어요. 관계 용어의 금융 의미는 [온톨로지](../../ONTOLOGY.md), 발행물 선정과 사용 범위는 [데이터 명세](../../DATA_MANIFEST.md)에 있습니다.

## DuckDB의 물리 스키마

`rg_etl`의 모든 테이블에 `namespace VARCHAR`, `snapshot VARCHAR`가 있습니다. 이 두 열과 아래 행 식별자 한 열이 각 테이블의 복합 기본 키예요. 표에서 키와 자료형을 한 번씩만 적었습니다. 실제 배포 DDL은 [DuckDB 스키마](../../db/duckdb/migrations/dev03_etl_001_staging.sql)를 참고하세요.

| 테이블 | 행 식별자 | 나머지 열과 자료형 | 현재 행 |
| --- | --- | --- | ---: |
| `source` | `source_id VARCHAR` | `url VARCHAR`, `raw_sha256 VARCHAR`, `filename VARCHAR` | 88 |
| `document` | `document_id VARCHAR` | `title VARCHAR`, `published_at DATE`, `date_span_id VARCHAR`, `source_url VARCHAR` | 36 |
| `span` | `span_id VARCHAR` | `document_id VARCHAR`, `source_id VARCHAR`, `page INTEGER`, `start_offset INTEGER`, `end_offset INTEGER`, `quote VARCHAR`, `location VARCHAR`, `normalized_sha256 VARCHAR` | 180 |
| `entity` | `entity_id VARCHAR` | `name VARCHAR` | 176 |
| `event` | `event_id VARCHAR` | `document_id VARCHAR`, `event_type VARCHAR`, `subject_id VARCHAR`, `span_id VARCHAR`, `event_date DATE`, `details JSON` | 43 |
| `relation` | `relation_id VARCHAR` | `origin_id VARCHAR`, `target_id VARCHAR`, `kind VARCHAR`, `span_id VARCHAR`, `stance VARCHAR` | 176 |

DuckDB v2.0.1의 운영 파일과 빈 메모리 DB에 정본 DDL을 적용한 결과를 대조했습니다. 열 순서, 자료형, NULL 허용 여부와 기본 키가 모두 일치해요. 6테이블 45열에 복합 기본 키 6개, 해당 키 열의 `NOT NULL` 18개가 있습니다. 명시적 외래 키와 별도 생성한 보조 인덱스는 각각 0개예요. 날짜와 원문 범위 같은 조건은 ETL과 조회 코드에서 검사합니다.

### 논리 ERD

아래 선은 ETL이 같은 `namespace` 및 `snapshot` 안에서 따라가는 참조입니다. 자식이 한 부모를 가리키는 것이 애플리케이션의 기대이고, DB가 실제로 강제하는 물리 제약은 위의 복합 기본 키예요. 운영 데이터에서 그림의 아홉 참조를 각각 `LEFT JOIN`으로 검사했으며, 부모를 찾지 못한 행은 각각 0개였습니다.

```mermaid
erDiagram
    SOURCE ||..o{ SPAN : source_id
    DOCUMENT ||..o{ SPAN : document_id
    SPAN ||..o{ DOCUMENT : date_span_id
    DOCUMENT ||..o{ EVENT : document_id
    ENTITY ||..o{ EVENT : subject_id
    SPAN ||..o{ EVENT : span_id
    ENTITY ||..o{ RELATION : origin_id
    ENTITY ||..o{ RELATION : target_id
    SPAN ||..o{ RELATION : span_id
```

`document.date_span_id`는 공개일의 증거이고, `event.event_date`는 문서 속 사건의 날짜입니다. 조회의 기준일은 공개일에 적용해요. `span.page`는 PDF에서 1부터 시작하고 HTML에서는 0입니다. `start_offset`을 포함하고 `end_offset`을 제외한 범위를 정규화된 페이지에서 잘라 `quote`와 맞춥니다. 전체 파일의 `raw_sha256`과 정규화된 페이지의 `normalized_sha256`을 함께 추적해요. [원문 검증 어댑터](../../src/riskgraph/adapters/analysis_runtime.py)

## DuckDB의 행이 Neo4j로 가는 방식

1. `source`, `document`, `span`, `entity`, `event` 행을 공통 `RG_ETL_Record` 노드로 투영합니다. 각 노드는 `RG_ETL_Source`, `RG_ETL_Document`, `RG_ETL_Span`, `RG_ETL_Entity`, `RG_ETL_Event` 중 하나를 추가로 가져요. `record_id`는 `테이블명:행식별자` 형식입니다. 예를 들어 과거 영풍제지의 키는 `entity:dartcorp-00141404`입니다. 노드 수는 각각 88, 36, 180, 176, 43으로 합계 523개예요. [노드 투영](../../db/neo4j/queries/dev03_etl_nodes.cypher)
2. `relation`은 별도 노드 대신 `origin_id`의 개체에서 `target_id`의 개체로 향하는 간선 한 개가 됩니다. `kind`에 `RG_ETL_`을 붙인 관계 타입, `relation_id`, `stance`, `evidence_id`, `document_id`, `published_at`을 보존해요. 대응하는 결정 사건의 근거 구간이 있으면 `decision_event_id`와 해당 금액, 통화, 금액 항목을 덧붙입니다. 176개 간선은 `risk` 15, `mitigation` 3, `provenance` 158개입니다. [DuckDB 계보 조인](../../db/duckdb/queries/dev03_etl_lineage.sql), [간선 투영](../../db/neo4j/queries/dev03_etl_edges.cypher)
3. `rg_etl_record_key`는 `RG_ETL_Record(namespace, snapshot, record_id)`의 유일성을 강제합니다. Neo4j 2026.10.2에서 제약의 `RANGE` 인덱스와 노드 및 관계 타입 `LOOKUP` 인덱스가 `ONLINE`이었어요. 아래 두 단계 조회의 실제 `EXPLAIN`은 `NodeUniqueIndexSeek`로 시작해 두 번의 `Expand(All)`을 수행했습니다. 간선 중복 방지는 출발점과 도착점, 관계 타입, 실행 범위와 `relation_id`를 포함한 `MERGE`에 의존합니다. [유일성 제약](../../db/neo4j/migrations/dev03_etl_001_record_constraint.cypher), [간선 쓰기](../../db/neo4j/queries/dev03_etl_edges.cypher)

제품은 먼저 DuckDB에서 기업과 공개일에 맞는 근거 ID를 구성해요. AutoRAG 검색 결과를 허용 목록과 대조한 뒤 Neo4j에서 두 간선 모두 기준일 이내이고 그중 하나 이상이 검색 시드인 경로를 가져옵니다. 조회 결과의 방향, 근거 ID, 날짜, 원천 해시와 인용 위치를 다시 DuckDB 및 원문과 맞춥니다. [제품용 SQL](../../db/duckdb/queries/dev02_etl_evidence.sql), [제품용 두 단계 Cypher](../../db/neo4j/queries/dev03_etl_paths.cypher)

## 버전, 증분과 오류 복구

스냅숏은 파싱한 전체 레코드의 직렬화 값에 대한 SHA-256입니다. 같은 입력을 다시 처리하면 동일 버전으로 귀결되고, 내용이 달라지면 다른 버전이 생겨요. 매 실행에서 원문 해시를 확인하고 입력 레코드를 다시 계산하는 비용이 듭니다. [재구축 구현](../../db/scripts/dev03_etl.py)

| 지점 | 쓰기와 실패 처리 |
| --- | --- |
| `staging.duckdb` | 여섯 테이블을 한 트랜잭션에서 `INSERT OR IGNORE`합니다. 파싱한 행 수와 저장한 수를 대조해 커밋하고 예외면 롤백해요. 커밋 후 모든 관계가 원문과 조인되는지 별도로 확인합니다. [적재 SQL](../../db/duckdb/queries/dev03_etl_stage.sql) |
| Neo4j | 스냅숏 노드와 간선을 한 쓰기 트랜잭션으로 투영하고 결과 건수를 확인합니다. DuckDB와 Neo4j는 각각 커밋하며, 같은 버전 재시도가 먼저 성공한 쪽의 행을 재사용해요. |
| `serving.duckdb` | 스냅숏 디렉터리에서 임시 DB를 완성하고 파일 권한을 `0400`으로 설정한 뒤 하드 링크로 게시합니다. 이미 존재하는 동일 버전 파일을 재사용해요. 제품 연결도 `read_only=True`로 엽니다. |
| 활성 전환 | 검증한 원문과 발췌, 그래프, AutoRAG MinSync 새로고침 성공을 확인한 뒤 영수증을 쓰고 `active.json`을 임시 파일 교체로 갱신합니다. 현재 요청은 포인터가 지정한 버전으로 모든 조회를 묶어요. |

기본 3문서로 DuckDB 커밋 직후 Bolt 연결 오류를 주입한 독립 시험에서는 해당 시도의 Neo4j 노드와 완료 영수증이 0개였습니다. 재시도로 신규 DuckDB 행 0개, Neo4j 노드 34개와 간선 8개가 복구됐어요. 같은 입력을 한 번 더 적용했을 때 두 저장소 모두 신규 쓰기가 0개였습니다. 36문서의 같은 입력 재실행도 두 저장소의 신규 행, 노드, 간선이 모두 0개였어요. [운영 평가](../../EVALUATION.md)

## 두 가지 읽기 전용 예시

**1. DuckDB에서 표지 인용의 계보를 읽습니다.** 세 위치 매개변수는 활성 `namespace`, `snapshot`, 분석 기준일 순입니다. 2023-08-17에는 0행, 2023-08-18에는 `DART-20230818000424-COVER` 1행(HTML, 149 이상 198 미만)이 반환됐어요. 해당 표지 원본의 SHA-256은 `93ea34aad5af4e8d1d3139002426c48125c1acc1ff0531b7aa45acbe0bcf87f8`입니다.

```sql
SELECT r.kind, d.document_id, d.published_at, s.span_id,
       s.page, s.start_offset, s.end_offset, src.raw_sha256
FROM rg_etl.relation r
JOIN rg_etl.span s USING (namespace, snapshot, span_id)
JOIN rg_etl.document d USING (namespace, snapshot, document_id)
JOIN rg_etl.source src USING (namespace, snapshot, source_id)
WHERE r.namespace = ? AND r.snapshot = ?
  AND r.kind = 'HAS_MAJOR_SHAREHOLDER' AND d.published_at <= CAST(? AS DATE)
ORDER BY d.document_id, s.span_id
```

**2. Neo4j에서 주주와 주식담보의 두 단계를 읽습니다.** 실제 DART 접수일 전날엔 0건, 당일에는 `영풍제지 → 대양금속 → 영풍제지 주식담보계약` 1건과 표지 및 담보계약 근거 ID 두 개가 반환됐습니다. 이 경로는 공시된 담보 설정을 보여줘요. [범용 경로 조회](../../db/neo4j/queries/dev03_etl_paths.cypher)

```cypher
MATCH (o:RG_ETL_Record:RG_ETL_Entity {
  namespace: $ns, snapshot: $snap, record_id: $origin
})-[a:RG_ETL_HAS_MAJOR_SHAREHOLDER]->(m:RG_ETL_Entity)
  -[b:RG_ETL_PLEDGES_SHARES]->(t:RG_ETL_Entity)
WHERE all(x IN [m,t] WHERE x.namespace=$ns AND x.snapshot=$snap)
  AND all(e IN [a,b] WHERE e.namespace=$ns AND e.snapshot=$snap
          AND e.published_at <= date($cutoff) AND e.evidence_id IN $allowed)
  AND any(e IN [a,b] WHERE e.evidence_id IN $seeds)
RETURN o.name AS issuer, m.name AS shareholder, t.name AS pledge,
       [a.evidence_id,b.evidence_id] AS evidence
ORDER BY evidence LIMIT 4
```

두 코드 블록을 그대로 실행하려면 운영 환경이 준비된 WSL 저장소 루트에서 아래 명령을 사용하세요. SQL은 읽기 전용 파일을 열고 Cypher는 조회만 호출합니다. 인증 값은 출력하지 않아요.

```bash
.venv/bin/python -B - <<'PY'
from pathlib import Path
import json
import re
import sys

import duckdb
from neo4j import RoutingControl

sys.path.insert(0, "db/scripts")
from dev03_evidence import bolt

active = json.loads(Path(".scratch/dev03-etl/active.json").read_text())
doc = Path("docs/development/database.md").read_text()
def block(language):
    return re.search(rf"(?ms)^```{language}\n(.*?)\n```$", doc).group(1)
keys = [active["namespace"], active["snapshot"]]
allowed = ["DART-20230818000424-COVER", "DART-20230818000424-PLEDGE"]
params = dict(ns=keys[0], snap=keys[1], origin="entity:dartcorp-00141404",
              allowed=allowed, seeds=[allowed[-1]])
with duckdb.connect(active["duckdb_path"], read_only=True) as db, bolt() as driver:
    for day in ["2023-08-17", "2023-08-18"]:
        sql_rows = db.execute(block("sql"), [*keys, day]).fetchall()
        graph_rows, _, _ = driver.execute_query(
            block("cypher"), parameters_={**params, "cutoff": day},
            database_="neo4j", routing_=RoutingControl.READ,
        )
        print(day, [r[3] for r in sql_rows], [r["evidence"] for r in graph_rows])
PY
```

이 문서와 대조한 SHA-256은 DuckDB DDL `92726e2f492f3cbce5a5a52030bc52740311778b43f4fa423011876bf4a3c424`, Neo4j 제약 DDL `2d9932c259bdfde926bebc819367a58aa4b02b6446e196a363d9555053763195`입니다.
