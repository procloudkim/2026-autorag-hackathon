# RiskGraph 구현 준비 체크리스트

## 현행 판정, AUD-01

갱신 시각 2026-12-10T14:51:42+09:00 KST. 개발 정본은 개발팀이 관리한다. 이 출력 문서는 READY-04 수락 판단과 당시 관측을 보존한다. 현행 기술 구성, DB 레이아웃 및 실행 증거는 [개발 구현 준비 정본](../../autorag-hackathon/docs/implementation-readiness.md), [READY-03 DB 실측](../../autorag-hackathon/.scratch/control/ready-03-db.md)에서 확인한다.

| 범위 | 판정 | 근거와 후속 |
| --- | --- | --- |
| DB 환경 스모크 | **PASS** | READY-03의 14:49 재검증 및 14:50 후속 검증에서 DuckDB와 인증된 Neo4j Bolt 읽기 모두 결과 42. Neo4j 2026.10.2 Community. Windows 독립 테스트에서도 인증 Bolt 결과 42를 확인했다고 AUD-01로 인계됐다. |
| HTTP 인증 스모크 | **PASS, Windows 독립 테스트 인계** | 정상 인증 HTTP 202, 미인증 HTTP 401. 이 세션은 상태 코드 보고를 수락했으며 원시 HTTP 실행 로그는 별도 확인 대상이다. |
| 전체 구현 환경 | **PARTIAL, 개발 정본 14:50 KST** | 환경 스모크 통과 항목과 전체 준비도를 구분한다. 행사 Qwen 생성 API는 키 대기, 로컬 Neo4j 이미지와 원격 이미지의 바이트 동일성은 미확인이다. |
| 제품 서비스 및 제출 영상 | **HOLD** | 제품 핵심 시나리오 및 서비스 런타임 API 호출, 영상 제작 및 재생 검증과 가산점은 별도 증빙을 받는다. |

## 보존 기록, 2026-12-10 14:40 KST

아래는 제한 셸에서 당시 얻은 관측과 초기 수락 기준이다. 현행 판정은 위 표 및 개발 정본을 따른다. 당시 `scripts/db/`는 운영 초안 경로이며 개발 정본상 현행 실행기 경로는 `db/scripts/`다.

**당시 READY-04 판정: HOLD.** 2026-12-10 14:40 KST 기준 Windows는 감시, WSL은 실행 환경이다. READY-02 및 READY-03에서 아래 설치, 실행, 구조 증빙을 받으면 READY-04가 수락 조건과 대조한다. 체크리스트의 실행 검증에는 제품이나 평가 데이터가 필요 없다.

| 구분 | 당시 수락 조건 | 당시 근거 |
| --- | --- | --- |
| 1. 공식 배포와 버전 | Python, 패키지 관리자, 컨테이너, 패키지 및 외부 서비스 각각의 배포 주체, 최신 안정 버전, 채택 버전, WSL 호환 범위와 확인 날짜를 기록한다. 안정판 중 최신 호환 버전을 채택하고, 공식 최신판과 채택판이 다르면 제약과 이유를 남긴다. 의존성은 프로젝트 잠금 파일과 배포 해시, 컨테이너는 공식 이미지 태그와 해석된 digest, AutoRAG Agent는 공식 릴리스나 커밋으로 식별한다. | DuckDB Python 2.0.1과 Neo4j 서버 2026.10.2는 공식 최신판과 일치한다. Neo4j 드라이버 6.4.1 및 pytest 9.2.0의 공식 배포를 확인했다. 나머지 도구의 최신 안정판 대조, Neo4j 이미지 digest, AutoRAG Agent 릴리스 잠금은 증빙 대기. |
| 2. WSL 설치와 재현성 | 승인된 WSL 환경에서 잠금 파일로 의존성을 설치하고 Python, uv, Docker Compose의 실제 버전을 기록한다. 설치 확인은 `uv lock --check`, `uv sync --check --locked`, `uv pip check` 결과 및 핵심 패키지 import로 증빙한다. API와 UI 서버는 준비된 환경에서 실행 경로와 상태 확인 방법을 증빙한다. | 기존 Python 3.12.3, uv 0.13.8, Compose 5.6.1 사용. 세 검증 명령 통과, 직접 의존성 및 개발 도구 18개가 잠금과 일치. FastAPI 0.166.0, Streamlit 1.68.0, Uvicorn 0.56.0, HTTPX 0.29.0 및 Neo4j 드라이버 import 성공. 서버 실행 증빙 대기. |
| 3. DuckDB 실제 SQL | 잠금 환경 Python에서 연결을 열고 읽기 쿼리를 실행해 엔진 버전과 기대값을 기록한다. | **PASS.** 메모리 연결에서 `SELECT version(), 1 AS readiness` 결과 `('v2.0.1', 1)`. |
| 4. Neo4j 실제 Cypher | 공식 Compose 이미지가 기동된 WSL 환경에서 서버 버전과 digest를 확인하고, 인증된 Bolt 연결로 `RETURN 1 AS readiness`를 실행해 `1`이 반환되는지 확인한다. | **UNKNOWN.** Compose에 `neo4j:2026.10.2`가 지정돼 있고 환경 점검 성공을 인계받았다. 이 세션에서는 Docker 소켓과 포트 7687 접근이 권한으로 차단됐으며 인증된 Cypher 결과는 미수신. |
| 5. Qwen 실제 API | 행사 키로 승인된 모델에 최소 1회 요청하고 성공 상태, 모델, 요청 식별자와 KST 시각을 민감정보 없이 기록한다. 필요하면 사용량과 비용을 별도로 기록한다. | **UNKNOWN.** 키 미등록으로 인계됐으며 이 세션 환경에도 등록 신호가 없다. 실제 호출 미확인. |
| 6. AutoRAG Agent 런타임 | 공식 버전 또는 커밋으로 고정하고, 설치 및 구동 후 Agent 인터페이스를 경유한 테스트 호출의 버전, 상태, 시각을 증빙한다. 서비스 연동 호출과 촬영 증거는 제출 가산점 기준으로 따로 확인한다. | **UNKNOWN.** 환경 점검 성공은 인계됐다. 버전, 구동 상태, 런타임 호출 결과는 독립 검증 대기. |
| 7. 구현 규칙 문서화 | 아래 TDD와 코드 구조 기준이 구현 문서에 반영됐는지 READY-02/03 인계에서 확인한다. | **문서화.** 아래 기준을 마련했다. 소스팀 저장소 반영은 증빙 대기. |
| 8. 제품 테스트 | 향후 실제 기능이 생기면 커밋, 테스트 명령, 결과와 실패 원인을 기록한다. 단위, DB 통합, 핵심 E2E를 각각 검증한다. | **미실행.** pytest 9.2.0 실행 파일과 버전만 확인했다. 제품 테스트 결과는 별도 인계 대상. |

잠금 증빙은 소스 저장소의 `uv.lock` SHA-256 `8f27e847d594cda76205b180c298bf5637cee5a329c8a229568feec094c99997`이다. 실행 증빙에는 항목, WSL 실행 맥락, 시각, 버전 또는 digest, 재현 명령, 기대값과 실측값, 종료 상태를 기록한다. 재설치가 필요하면 READY-02/03 담당 세션의 작업 영역에서 공식 패키지 인덱스와 기존 잠금으로 `uv sync --locked`를 실행한다. 이 운영 세션에서는 기존 설치를 읽기 전용으로 검증했다.

### 당시 단위별 TDD 및 코드 구조

- 유스케이스마다 실패하는 단위 테스트를 먼저 작성하고, 최소 구현으로 통과시킨 뒤 리팩터링하고 재실행한다. DB와 API는 단위 테스트에서 포트를 통해 대체하고, 실제 연결은 통합 테스트에 둔다.
- 도메인과 유스케이스는 FastAPI, Streamlit, DB 드라이버, 외부 SDK에 의존하지 않도록 한다. 외부 I/O는 경계 인터페이스와 어댑터로 연결하고 조립은 진입점에서 한다. 함수는 한 가지 책임과 명확한 이름을 갖게 하고 I/O 경계에서 입력 검증과 오류 처리를 수행한다.
- DB 스키마와 마이그레이션은 `db/duckdb/migrations/`, `db/neo4j/migrations/`에, 재사용 SQL과 Cypher는 `db/duckdb/queries/`, `db/neo4j/queries/`에 둔다. 실행 및 관리 스크립트는 `scripts/db/`에 둔다. DB별 어댑터는 쿼리를 참조하고 입력값을 파라미터로 전달한다. 단위 및 통합 테스트는 각각 `tests/unit/`, `tests/integration/`에 둔다. 이 경로들은 구현 규칙이다.

### 당시 사용자 개입

- Qwen 키는 참가자가 승인된 WSL 실행 환경에 등록하고 등록 여부만 인계한다. Qwen 비용과 Codex 계정 사용량은 각각 기록한다.
- Neo4j 증빙은 Docker 및 Bolt 권한이 있는 기존 담당 세션에서 확인한다. 그 세션에도 접근이 없을 때만 사용자나 환경 소유자가 필요한 권한을 승인한다.
- 선택 지원은 담당 세션의 비밀값이 제거된 실행 결과 공유 또는 WSL 호스트에서의 결과 교차 확인이다.

공식 근거는 [DuckDB Python 릴리스](https://github.com/duckdb/duckdb-python/releases/tag/v2.0.1), [Neo4j Operations Manual](https://neo4j.com/docs/operations-manual/current/), [Neo4j 공식 Docker 이미지 안내](https://neo4j.com/docs/operations-manual/current/docker/introduction/), [Neo4j Python 드라이버](https://pypi.org/project/neo4j/6.4.1/), [pytest 배포](https://pypi.org/project/pytest/9.2.0/), [uv 잠금 및 동기화](https://docs.astral.sh/uv/concepts/projects/sync/), [AutoRAG Agent 릴리스](https://github.com/Marker-Inc-Korea/AutoRAG/releases), [Alibaba Cloud Qwen API 문서](https://help.aliyun.com/en/model-studio/compatibility-of-openai-with-dashscope)다.
