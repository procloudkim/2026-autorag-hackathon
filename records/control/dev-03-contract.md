State: IN_PROGRESS

# DEV-03 근거 및 그래프 계약

공개 경로는 `data/manifest.jsonl`입니다. UTF-8 JSON Lines이며 한 줄은 공식 문서 한 버전입니다. 키는 `document_id`, `title`, `published_at`(검증된 공개일 YYYY-MM-DD, 미검증 시 null), `source_url`, `status`, `evidence`입니다. evidence는 `evidence_id`, `location`, `entities`(안정 ID와 이름), `relations`(from, to, type) 목록입니다. 관계는 상위 evidence ID와 날짜를 상속합니다. 본문은 로컬 `corpus/dev03/`에만 보관합니다.

Neo4j에는 `DEV03Entity {entity_id,name}`와 방향성 `DEV03_RELATION {kind,evidence_id,document_id,published_at,source_url,location}`을 적재합니다. 동일 관계 재적재는 병합됩니다. 검증되지 않은 문서의 관계는 입력에 포함하지 않습니다. 기준일은 KST 일자 포함 비교입니다. 제품 API/UI와 Git 발행은 각 담당이 소유합니다.
