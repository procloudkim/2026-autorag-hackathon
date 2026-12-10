State: DB_SMOKE_VERIFIED

# READY-03 RiskGraph DB 준비

2026-12-10 KST, AX-BASE WSL, Linux amd64. Windows는 감시 역할이며 설치 및 검증 명령은 WSL에서 실행했습니다.

## 환경 및 구현 준비 체크리스트

| 구분 | 확인 항목 | 결과 |
| --- | --- | --- |
| 실행 플랫폼 | WSL Python과 프로젝트 가상환경, Docker 데몬 접근 | Python 3.12.3 확인. Docker 소켓의 샌드박스 접근 거부 후 승인된 읽기 전용 명령으로 확인 |
| Python 패키지 출처와 잠금 | 공식 DuckDB Python 배포, Neo4j Bolt 드라이버, 설치 버전과 `uv.lock` 대조 | 기존 READY-02 가상환경의 DuckDB 2.0.1 및 Neo4j 드라이버 6.4.1 확인. 잠금에 PyPI 출처와 해시가 있습니다. 중복 설치 없이 설치된 패키지를 사용했습니다. [DuckDB 설치 문서](https://duckdb.org/docs/guides/python/install), [공식 DuckDB PyPI 배포](https://pypi.org/project/duckdb/), [Neo4j Python 드라이버](https://neo4j.com/docs/python-manual/current/) |
| DB 이미지 출처와 버전 | Neo4j Community 공식 이미지, 버전 태그 및 다이제스트 확인 | 공식 최신과 Compose 태그, 실행 중인 엔진 모두 2026.10.2. 이미지는 아래 다이제스트 기록 참조. [Neo4j 릴리스](https://neo4j.com/release-notes/database/), [Docker 공식 이미지](https://hub.docker.com/_/neo4j) |
| 실행 및 인증 | DuckDB 엔진의 SQL, Neo4j Community 인증 Bolt, 잘못된 자격의 실패 확인 | 양쪽 쿼리 결과 42. 잘못된 Bolt 자격은 종료 코드 1. 포트 healthcheck도 healthy로 관측했으며 Bolt 인증의 검증 근거는 실제 쿼리 결과입니다. |
| 구조와 경계 | 읽기 쿼리, 마이그레이션, 운영 실행기 분리 | SQL은 `db/duckdb/queries/`, Cypher는 `db/neo4j/queries/`, 마이그레이션 위치는 각 엔진의 `migrations/`, 테스트와 실행기는 `db/scripts/`입니다. 마이그레이션은 작성 또는 실행할 시점까지 빈 디렉터리로 유지합니다. 이후 제품 구현 시 도메인·유스케이스가 DB 드라이버나 쿼리 경로에 의존하지 않게 하고 인프라 어댑터에 DB 호출을 둡니다. |
| 검증 방식 | 작은 동작 단위 TDD, 정해진 읽기 쿼리, 값 바인딩, 인증 정보 비출력 | CLI 실패 계약의 red→green→refactor와 실제 두 엔진의 스모크를 확인했습니다. 스모크는 제품 또는 평가 데이터를 쓰거나 조회하지 않습니다. |

## 이미지 선택과 다이제스트

- 현재 Compose 태그 `neo4j:2026.10.2`의 로컬 RepoDigest는 `neo4j@sha256:4a2fd4f41ce384aa7d6a74b399f22c202e154f3966119c28a18ed9a500904f5e`입니다. 실행 컨테이너 `riskgraph-neo4j-1`의 이미지 ID와 동일한 값입니다. 기존 컨테이너를 사용해 인증과 쿼리를 검증했습니다.
- Docker Hub 공식 태그의 조회 시점 OCI 인덱스 다이제스트는 `sha256:b7e43b361ed07269cd64dc00bfc8127f61606062dcf42fbbf12527071419bcd7`입니다. linux/amd64 매니페스트는 `sha256:2bc859927b91dd0e4d8648684efdf111811c5b1a3f1ee9c7e2eae6d45afbd28a`, 이미지 설정 ID는 `sha256:29afe44c60addad2304cbdb79a93c90bd49bceb44aa8d5a31a3466f63a585279`입니다. 매니페스트가 표기한 변형은 `2026.10.2-community-trixie`입니다.
- 새 설치에서 원격 이미지를 고정할 때 사용할 참조는 `docker.io/library/neo4j:2026.10.2@sha256:b7e43b361ed07269cd64dc00bfc8127f61606062dcf42fbbf12527071419bcd7`입니다. 이 원격 이미지의 바이트와 현재 로컬 이미지가 같다고 확인할 수 없습니다. 최신 엔진 버전이 현재보다 높지 않아 기존 Compose 태그, 실행 컨테이너 및 볼륨을 유지했습니다. 원격 다이제스트는 조회·기록 상태이며 배포에 적용하거나 재기동하지 않았습니다.

## 재현 명령

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s db/scripts -v
.venv/bin/python db/scripts/smoke.py duckdb
.venv/bin/python db/scripts/smoke.py neo4j
docker compose ps
docker image inspect neo4j:2026.10.2 --format '{{json .RepoDigests}}'
docker inspect --type container --format '{{.Image}}' riskgraph-neo4j-1
docker buildx imagetools inspect docker.io/library/neo4j:2026.10.2 --format '{{json .Manifest.Digest}}'
```

- DuckDB 결과 `PASS duckdb: engine=DuckDB version=v2.0.1 result=42`. 메모리 접속에서 엔진의 `version()` 및 바인딩한 41에 1을 더하는 SQL을 실행했습니다.
- Neo4j 결과 `PASS neo4j: engine=Neo4j version=2026.10.2 edition=community result=42`. 승인된 WSL 실행에서 기존 로컬 인증 파일로 루프백 Bolt와 기본 `neo4j` 데이터베이스에 접속했습니다. 읽기 라우팅으로 `dbms.components()`의 Neo4j Kernel 행을 조회하고 41을 바인딩했습니다. 자격과 제품·평가 레코드는 출력하지 않았습니다.
- 기본 샌드박스의 Bolt 연결은 `FAIL neo4j: ServiceUnavailable`을 반환했습니다. 승인된 실행에서 임시 가짜 자격은 `FAIL neo4j: AuthError`, 종료 코드 1, 표준 출력 없음으로 확인했습니다. 기존 자격 파일은 그대로 사용했습니다.

## TDD 실행 기록

1. Red. 자격 파일이 없는 임시 홈으로 CLI를 호출하는 테스트를 먼저 실행했습니다. 실행기 구현 전 종료 코드 2가 나와 기대 코드 1의 단언이 실패했습니다.
2. Green. 파일 누락 또는 잘못된 형식을 실패로 처리하고 오류는 표준 오류에만 출력하도록 구현한 뒤 동일 테스트 1건이 통과했습니다.
3. Refactor. Bolt 결과의 엔진·버전·에디션·계산값 추출을 한곳에 모았습니다. 실제 DB 통합 점검에서 `dbms.components()`가 Cypher 행도 반환하는 것을 확인해 구성 요소를 바인딩한 조건으로 한정했습니다. 같은 단위 테스트와 DuckDB 및 인증된 Neo4j 스모크를 재실행했습니다.

## 14:49 KST 재검증

Docker Hub 공식 이미지 목록에서 Community `latest`와 `2026.10.2`가 같은 태그 그룹임을 확인했습니다. AX-BASE에서 `.venv/bin/python -B -m pytest -q -p no:cacheprovider db/scripts/test_smoke.py`로 1건이 통과했고, `.venv/bin/python -B db/scripts/smoke.py duckdb`와 `.venv/bin/python -B db/scripts/smoke.py neo4j`는 각각 결과 42로 통과했습니다. 점검 전후 `docker inspect --format '{{.Id}} {{.State.StartedAt}}' riskgraph-neo4j-1`의 ID와 기동 시각이 같았습니다.

## GOV-01 결정 기록

결정 `2001.01`~`2001.06`의 선택, 근거와 후속은 [ADR 2001](../../docs/adr/2001-database-runtime-and-verification.md)에 기록했습니다.

GOV-01 연결 검증에서 `14:50 KST`에 동일 pytest 명령으로 1건이 통과했고 두 스모크 명령 모두 결과 42를 반환했습니다.

## 14:52 KST Windows 경유 재검증

Windows `wsl.exe`를 거쳐 AX-BASE의 기존 `db/` 실행기와 테스트를 실행했습니다. 기대값은 두 DB 모두 42와 테스트 1건 통과였습니다. Windows 경유 세 명령 모두 종료 코드 0을 반환했습니다.

```bash
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/.venv/bin/python -B ~/autorag-hackathon/db/scripts/smoke.py duckdb
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/.venv/bin/python -B ~/autorag-hackathon/db/scripts/smoke.py neo4j
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/.venv/bin/python -B -m pytest -q -p no:cacheprovider ~/autorag-hackathon/db/scripts/test_smoke.py
```

- `PASS duckdb: engine=DuckDB version=v2.0.1 result=42`. SQL에서 41을 바인딩했습니다.
- `PASS neo4j: engine=Neo4j version=2026.10.2 edition=community result=42`. 기존 자격으로 Bolt 읽기 라우팅을 실행하고 구성 요소와 41을 바인딩했습니다. 컨테이너 ID와 시작 시각은 점검 전후에 같았습니다.
- `1 passed`. 기존 TDD의 red 전후 근거는 위 TDD 실행 기록에 유지했습니다. 이번에는 같은 테스트를 다시 실행했습니다.

공식 저장소에 다이제스트 자체로 질의한 결과 로컬 RepoDigest `sha256:4a2fd4f41ce384aa7d6a74b399f22c202e154f3966119c28a18ed9a500904f5e`가 공식 `docker.io/library/neo4j`의 OCI 인덱스로 확인됐습니다. 이 인덱스의 linux/amd64 매니페스트는 `sha256:1a394b57ffc7db5253d59d2a7db0b66aed387399bd6838888d4a64b30b4eeb9c`입니다. 같은 시점에 현재 태그 `2026.10.2`의 인덱스는 `sha256:b7e43b361ed07269cd64dc00bfc8127f61606062dcf42fbbf12527071419bcd7`를 반환했습니다. 공식 저장소에서 두 참조를 각각 확인했으며 이번 실구동은 기존 로컬 RepoDigest의 컨테이너에서 수행했습니다. [Docker 공식 이미지](https://hub.docker.com/_/neo4j)

```bash
docker image inspect neo4j:2026.10.2 --format '{{json .RepoDigests}}'
docker buildx imagetools inspect docker.io/library/neo4j@sha256:4a2fd4f41ce384aa7d6a74b399f22c202e154f3966119c28a18ed9a500904f5e --format '{{json .Manifest.Digest}}'
docker buildx imagetools inspect docker.io/library/neo4j:2026.10.2 --format '{{json .Manifest.Digest}}'
```

관련 결정은 [2001.02, 2001.03, 2001.05, 2001.06, 2001.07](../../docs/adr/2001-database-runtime-and-verification.md)입니다.
