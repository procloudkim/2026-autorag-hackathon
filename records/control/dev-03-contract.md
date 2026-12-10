State: LOCAL_VERIFIED

# DEV-03 근거 및 그래프 계약

공개 경로는 `data/manifest.jsonl`입니다. UTF-8 JSON Lines이며 한 줄은 공식 문서 한 버전입니다. 키는 `document_id`, `title`, `published_at`(검증된 공개일 YYYY-MM-DD, 미검증 시 null), `source_url`, `status`, `evidence`입니다. evidence는 `evidence_id`, `location`, `entities`(안정 ID와 이름), `relations`(from, to, type) 목록입니다. 관계는 상위 evidence ID와 날짜를 상속합니다. 본문은 로컬 `corpus/dev03/`에만 보관합니다.

Neo4j에는 `DEV03Entity {entity_id,name}`와 방향성 `DEV03_RELATION {kind,evidence_id,document_id,published_at,source_url,location}`을 적재합니다. 동일 관계 재적재는 병합됩니다. 검증되지 않은 문서의 관계는 입력에 포함하지 않습니다. 기준일은 KST 일자 포함 비교입니다. 제품 API/UI와 Git 발행은 각 담당이 소유합니다.

## 15:04 KST 개발 결과 및 공유 경계

- 공유 계약과 재현 명령은 [data/README-dev03.md](../../data/README-dev03.md), 버전·날짜·공식 위치·근거 ID·개체·관계는 [data/manifest.jsonl](../../data/manifest.jsonl)입니다. DEV-02는 태영건설 `TY-KIS-rs20230616-39-p1`을 완화 근거로, 신라젠 `SL-KIND-20190319002301-20C-COUNTER`를 긍정적 평가 시 변경 없음으로 표시할 수 있습니다. 영풍제지는 최대주주와 확인 가능한 담보계약까지만 표시하고 담보 실행 또는 지배력 변경의 실제 발생은 유보합니다.
- KIND 제30회 발행결정 공식 HTML, 한국신용평가 `rs20230616-39.pdf`, DART 접수 `20230818000424`의 메인 및 공식 뷰어 요소 1/15를 WSL에서 취득했습니다. DART 메인 HTML 제목에는 블루산업개발이 표시됩니다. 당시 보고자는 원문 표지와 계약표의 주식회사 대양금속 표기를 따랐습니다. 별도 정정본 계보나 사후 담보 실행을 확인한 것으로 처리하지 않습니다.
- 원문 5개와 위치를 검증한 발췌 7개는 무시된 `corpus/dev03/`에만 있습니다. 로컬 원문 해시는 취득기 출력으로 확인할 수 있습니다. 원문이 필요한 제품 검색은 `/corpus/dev03`에서 근거 ID와 기준일을 확인하고 비교 전용 복제 경로는 피합니다.
- `load`를 두 번 실행한 후 인증된 Neo4j에서 관계 8개를 확인했습니다. 세 사례의 실제 2-hop 경로는 각각 신라젠 → 제30회 전환사채 → 무용성 평가, 태영건설 → PF 보증 → 조건부 상환부담 전이, 영풍제지 → 대양금속 → 주식담보계약입니다. Neo4j에 모든 실제 근거 ID를 전달해도 공개일 하루 전에는 세 경로가 모두 제외됐고 공개일 당일에는 포함됐습니다. 해당 경로와 인용이 없으면 유보입니다.
- B0는 DuckDB 키워드 점수, E1은 실제 AutoRAG Lite 검색 결과 및 Neo4j 2-hop 확장입니다. 같은 적격 발췌, 질문 토큰, 출력 예산 4를 사용했습니다. 세 긍정 사례는 양쪽 모두 목표 경로의 근거를 찾았고, 신라젠 공개일 전 제어 사례는 양쪽 모두 근거가 없었습니다. AutoRAG의 관측 방법은 `minsync-bm25`이며 벡터 검색과 LLM 생성은 미실측입니다. 세 사례에서 성능 우위를 관측하지 못했습니다. [로컬 비교 출력](../../eval/dev03/comparison.jsonl)
- TDD 최초 수집 red는 미구현 모듈 import 실패였고, 구현 후 기준일 포함·미검증 제외·부분 인용 유보·매니페스트 검증이 통과했습니다. AutoRAG 스코프 경계 테스트 red는 함수 부재였고 구현 후 통과했습니다. 발행결정을 실제 발행으로 읽을 수 있는 관계 경계는 `ISSUED_BOND != ANNOUNCED_BOND_ISSUANCE`로 red를 확인했습니다. 메타데이터 수정 및 LOAD 키에서 바뀔 수 있는 관계 종류를 분리한 뒤 재적재해 중복 없이 통과했습니다. [테스트](../../db/scripts/test_dev03_evidence.py)
- 발행 담당은 DEV-03의 `data/manifest.jsonl`, `data/README-dev03.md`, `db/`의 `dev03_*` 및 테스트, ADR 2003을 같은 후속 스냅샷에 포함합니다. 원문과 평가 출력은 Git 제외 상태입니다. API와 UI 수정은 각 소유자가 진행합니다.
