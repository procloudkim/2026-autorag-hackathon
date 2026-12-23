# RiskGraph 구현 준비 체크리스트

**환경 준비 PARTIAL. DEV-01 제품 개발 진행 중.** 2026-12-10 15:00 KST 사용자가 개발 시작을 지시했습니다. 환경 최신화와 Windows의 사후 감사는 개발과 병행합니다. 초기 READY 관측은 당시 시각으로 보존합니다. [DEV-01 인계](../.scratch/control/task.md), [로컬 기동 및 재현](../README.md)

**제품 후속 실측.** 원문에서 활성 DuckDB, Neo4j 및 AutoRAG까지 재구축했습니다. 당시의 READY 스모크와 제품 데이터 검증은 각각 해당 실행 범위를 따릅니다. [현재 스냅샷의 원문 및 서비스 실측](graph-etl-results.md), [재취득과 로컬 기동](../README.md), [총괄 결정](adr/0007-product-integration-and-source-provenance.md)

14:46 KST 전후의 Windows → AX-BASE 결과는 사용자가 전달한 독립 감사 실측입니다. 아래 PASS는 각 행에 적힌 동작 범위에 적용합니다. 임시 루프백과 DB 읽기는 환경 스모크이며, RiskGraph의 실제 검색, 생성, 인용을 연결한 서비스 E2E는 14:46 당시 미실행이었습니다. 후속 DEV 결과는 별도 실행 ID로 판정합니다. [감사 수신 기록](../.scratch/control/task.md#windows-smoke), [판정 결정 0005.06](adr/0005-orchestration-and-readiness.md)

**읽는 법.** 각 행의 최신 값은 공식 배포처의 당시 안정판, 고정 값은 저장소 선언 또는 잠금, 실설치는 해당 환경에서 읽은 값입니다. 모든 시각은 KST입니다. 별도 표기가 없는 공식 조회는 2026-12-10 14:39~14:43, WSL 샌드박스 관측은 14:39~14:42입니다. 버전 개념이 없는 정책과 프로토콜에는 해당없음을 표시합니다. 명령은 저장소 루트에서 실행합니다.

| 상태 | 판정 |
| --- | --- |
| PASS | 표시한 환경에서 해당 행의 최소 조건을 직접 확인했습니다. |
| FAIL | 실행했지만 기대 결과를 얻지 못했습니다. |
| BLOCKED | 키, 소켓 접근 등 확인된 선행 조건이 실행을 막습니다. |
| PENDING | 해당 경계의 실측이나 버전 근거가 아직 없습니다. |

**15:00 KST 의존성 판정.** READY-02는 별도 환경에서 검증한 Python 3.15.3, Torch 2.15.0+cpu, Transformers 5.27.0, Sentence Transformers 6.3.0을 프로젝트 기본으로 전환했습니다. 프로젝트 전용 uv 0.13.13으로 잠금과 설치 105개를 다시 대조했습니다. 기존 Python 3.12.3 환경, 선언 및 잠금은 `.scratch/runtime/rollback-py312/`에 보존했습니다. 당시 Qwen 생성 API에는 키 등록이 필요했습니다. 이후 상태는 5장에 있습니다. [READY-02 근거](../.scratch/control/ready-02-stack.md)

## 1. 실행 환경과 도구 | READY-02 RAG-coder

호스트 도구의 최신 값은 비교 기준입니다. 운영체제나 시스템 도구의 전역 업그레이드는 범위 밖입니다. 실제 구동과 버전 차이를 별도로 적었습니다.

| 항목과 공식 출처 | 최신 안정 / 프로젝트 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [WSL](https://github.com/microsoft/WSL/releases/latest), [Ubuntu](https://releases.ubuntu.com/) | WSL 3.0.5, Ubuntu LTS 26.04.1 / WSL2와 Ubuntu 24.04 / 커널 6.18.33.2-microsoft-standard-WSL2, Ubuntu 24.04.5 LTS x86_64 | `uname -srm`, `cat /etc/os-release`로 대상 플랫폼 식별 | PASS 실행 플랫폼 일치. Windows 측 WSL 패키지 버전은 미측정입니다. |
| [Python](https://www.python.org/downloads/release/python-3153/) | 3.15.3 / `.python-version` 3.15.3 및 `>=3.15.3,<3.16` / 프로젝트 3.15.3, Ubuntu 기본 3.12.3-1ubuntu0.18 | `.venv/bin/python --version`, `dpkg-query -W python3.12` | PASS 공식 Astral 20261208 아카이브 SHA를 지정해 관리형 Python을 저장소 로컬에 설치했습니다. Ubuntu 기본 Python 바이너리 SHA는 전후 동일합니다. |
| [uv](https://github.com/astral-sh/uv/releases/tag/0.13.13) | 0.13.13 / 프로젝트 도구 경로 0.13.13 / 해당 바이너리 0.13.13, 기존 PATH 0.13.8 | `.scratch/tools/uv/0.13.13/uv --version`과 동일 바이너리로 `lock --check --offline --no-cache` | PASS 공식 아카이브 SHA를 검증하고 프로젝트 환경에서 잠금 및 의존성 105개 확인. |
| [Git](https://git-scm.com/install/) | 2.56.1 / 고정 없음 / 2.43.0 | `git --version`, `git status --short`로 버전과 작업 트리 읽기 | PASS 현재 호스트 도구로 저장소 확인. 시스템 전역 변경은 범위 밖입니다. |
| [Node.js](https://nodejs.org/en/download) | 26.15.0 LTS, 24 계열 24.24.0 / AutoRAG 이미지 `node:24-bookworm-slim` / WSL CLI 26.13.1, 컨테이너 미측정 | `node --version`, `docker exec autorag-hackathon node --version`으로 각 실행 위치 구분 | PASS WSL CLI. 컨테이너 버전은 기존 Docker 접근 경로에서 확인합니다. |
| [Docker Engine](https://docs.docker.com/engine/release-notes/29/), [Compose](https://github.com/docker/compose/releases/latest) | 29.10.1, 5.8.1 / 시스템 도구 고정 없음 / 클라이언트 29.9.2, Compose 5.6.1, 데몬 미측정 | `docker compose config -q` 종료 0, `docker compose ps`로 서비스 조회 | PASS 구성 검사. BLOCKED 이 샌드박스의 Docker 소켓 접근 거부. 승인된 호스트의 데이터베이스 검증은 3절에서 관리합니다. |

## 2. 의존성 공급망과 앱 패키지 | READY-02 RAG-coder

실제 Python 패키지 설치 경로는 `.venv`입니다. 14:36 실패 기록 이후 18개 직접 및 개발 패키지의 잠금과 설치 버전이 모두 일치했고 18개 임포트가 통과했습니다. 현재 환경은 프로젝트 uv로 `sync --locked`를 실행해 구성했습니다. [선언](../pyproject.toml), [잠금](../uv.lock), [READY-02 원본 실측](../.scratch/control/ready-02-stack.md), [uv 공식 설치 동작](https://docs.astral.sh/uv/concepts/projects/sync/)

| 항목과 공식 출처 | 최신 안정 / 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [PyPI](https://pypi.org/), [PyTorch CPU 인덱스](https://download.pytorch.org/whl/cpu/torch/) | 레지스트리 패키지 105개 / 잠금 SHA-256 `842798ec1f5775a85ee66192e85b824eb0ea77e100c39322f203c48437f830dc` | 프로젝트 uv로 `sync --check --locked --offline --no-cache` 및 `pip check --python .venv/bin/python` | PASS 변경 0건, 호환 오류 0건. 공식 레지스트리와 잠금 아티팩트 SHA-256 항목을 확인했습니다. |
| 원문 파서 [Beautiful Soup](https://pypi.org/project/beautifulsoup4/), [defusedxml](https://pypi.org/project/defusedxml/), [pypdf](https://pypi.org/project/pypdf/) | 순서대로 4.15.0, 0.7.1, 7.3.1. 최신 = 고정 = 설치 | `.venv/bin/python -c "from bs4 import BeautifulSoup as B; from defusedxml import ElementTree as E; from pypdf import PdfWriter; assert B('<p>ok</p>','html.parser').p.text == E.fromstring('<p>ok</p>').text; PdfWriter()"` 종료 0 | PASS 메모리 파싱 및 PDF 작성기 초기화. 실제 원문은 제품 단계에서 검증합니다. |
| 백엔드 [FastAPI](https://pypi.org/project/fastapi/), [Pydantic](https://pypi.org/project/pydantic/), [HTTPX](https://pypi.org/project/httpx/), [Uvicorn](https://pypi.org/project/uvicorn/) | 0.166.0, 2.14.4, 0.29.0, 0.56.0. 최신 = 고정 = 설치 | `.venv/bin/python -c "from fastapi import FastAPI; assert FastAPI().openapi()['openapi']"`와 READY-02의 ASGI 메모리 요청으로 응답 200 확인 | PASS 스키마와 메모리 요청 200. 제한 셸의 TCP 소켓 생성은 BLOCKED였으나 Windows → AX-BASE의 임시 루프백에서 `GET /ready`가 HTTP 200과 JSON `{"ok":true}`를 반환했습니다. |
| UI [Streamlit](https://pypi.org/project/streamlit/), [Pyvis](https://pypi.org/project/pyvis/) | 1.68.0, 0.3.2. 최신 = 고정 = 설치 | `.venv/bin/python -c "import streamlit; from pyvis.network import Network; assert not Network().nodes"` 종료 0 | PASS 임포트와 빈 그래프 초기화. Windows → AX-BASE의 임시 Streamlit에서 `GET /_stcore/health`가 HTTP 200과 본문 `ok`를 반환했습니다. |

## 3. 저장소와 데이터 | READY-03 RAG-codeer-2

| 항목과 공식 출처 | 최신 안정 / 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [DuckDB Python](https://pypi.org/project/duckdb/), [DB API](https://duckdb.org/docs/stable/clients/python/dbapi) | 2.0.1 / 2.0.1 / 2.0.1 | `.venv/bin/python -c "import duckdb; print(duckdb.connect(':memory:').execute('SELECT version(), ?::INTEGER+1',[1]).fetchone())"` | PASS 결과 `('v2.0.1', 2)`. Windows 독립 감사의 바인딩 SQL도 42를 반환했습니다. 14:44에 저장소 명령 `.venv/bin/python -B db/scripts/smoke.py duckdb`도 재실행해 바인드 값 41에 대한 결과 42와 서버리스 엔진 버전을 확인했습니다. |
| [Polars](https://pypi.org/project/polars/), [PyArrow/Parquet](https://pypi.org/project/pyarrow/) | 2.2.0, 26.0.1. 최신 = 고정 = 설치. Parquet는 파일 형식 | `.venv/bin/python`에서 `pq.write_table(pa.table({'n':[1]}), buf)` 후 `pq.read_table(buf)`로 메모리 왕복 | PASS 값 1 복원, Polars 합계 1. READY-02도 2행 왕복 확인. |
| [Neo4j Community 공식 이미지](https://hub.docker.com/_/neo4j), [Python 드라이버](https://pypi.org/project/neo4j/) | 서버 2026.10.2 / Compose `neo4j:2026.10.2` / 2026.10.2 Community. 드라이버 6.4.1 / 6.4.1 / 6.4.1 | `.venv/bin/python -B db/scripts/smoke.py neo4j` | PASS Windows 독립 감사의 인증된 Bolt 매개변수 `RETURN` 결과 42. 14:49 AX-BASE에서도 기존 컨테이너의 인증된 읽기 결과는 42였습니다. 점검 전후 컨테이너 ID와 시작 시각도 일치했습니다. 앞선 제한 셸에서는 `ServiceUnavailable`이었습니다. 로컬과 원격 다이제스트는 [READY-03 근거](../.scratch/control/ready-03-db.md)에 기록했습니다. |

**이미지 출처 조회 PASS, 현재 태그의 새 이미지 구동 PENDING.** Windows 감사에서 확인한 공식 Neo4j 다이제스트는 `sha256:4a2fd4f41ce384aa7d6a74b399f22c202e154f3966119c28a18ed9a500904f5e`입니다. 14:52 KST READY-03도 기존 로컬 RepoDigest가 이 인덱스에 해당하고 당시 태그는 다른 OCI 인덱스를 가리킨다는 점을 공식 저장소에서 확인했습니다. Windows를 거쳐 기존 AX-BASE에서 재실행한 DuckDB와 인증된 Neo4j 모두 42를 반환했고 기존 회귀 테스트는 1건 통과했습니다. 현재 태그의 다이제스트로 새 컨테이너를 구동하는 검증은 보류입니다. [다이제스트와 재현 명령](../.scratch/control/ready-03-db.md), [담당 결정 2001.03 및 2001.07](adr/2001-database-runtime-and-verification.md)

## 4. 검색과 임베딩 | READY-02 RAG-coder

| 항목과 공식 출처 | 최신 안정 / 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [AutoRAG Librarian](https://github.com/Marker-Inc-Korea/AutoRAG/releases/tag/v2.17.2), [설치 안내](https://autorag-docs.nomadamas.org/guide/installation) | 2.17.2 / [Dockerfile](../environment/Dockerfile) 2.17.2 / 실행 패키지 버전 PENDING | MCP `autorag_status({})`, 기존 격리 문구 검색. 호스트에서 `docker exec autorag-hackathon autorag --version` | PASS Windows 감사 당시 AutoRAG Lite 상태 응답은 `state=success`, `stale=false`였고 `duplicate-scan-failed` 경고가 남았습니다. 앞선 MCP 점검에서는 기존 문구 1건, `stale=true`, `parser-changed`, `dupey ENOENT`를 관측했습니다. 중복 검사 복구, 실행 패키지 버전, 앱 검색 경로는 미확인입니다. |
| [MinSync](https://github.com/NomaDamas/MinSync/releases/tag/v0.7.10) | 공식 최신 및 운영 런처 0.7.10 / 복구 런처 0.7.9 | 운영 이미지 격리 교차 읽기 및 증분 갱신, 운영 인덱스 복사본 BM25 대조, 운영 런처 버전 및 MCP 표식 검색 | PASS 기존 glibc 2.43 런처로 운영 전환. bare 호출은 GLIBC_2.43 요구로 실패합니다. 전환 후 MCP success와 결과 1건 확인, stale=true는 별도입니다. [1001.07~10](adr/1001-retrieval-runtime-and-evidence.md) |
| [Torch](https://pypi.org/project/torch/), [Sentence Transformers](https://pypi.org/project/sentence-transformers/), [Transformers](https://pypi.org/project/transformers/) | 최신 2.15.0, 6.3.0, 5.27.0 / 고정 = 설치 2.15.0+cpu, 6.3.0, 5.27.0 | 아래 모델 스모크 | PASS 기본 환경에서 동일 Qwen 스냅샷으로 한국어 2문장 CPU float32 임베딩. 모든 값이 유한하고 노름은 각각 1.0입니다. |
| [Qwen3-Embedding-0.6B 모델 카드](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B), [공식 리비전](https://huggingface.co/api/models/Qwen/Qwen3-Embedding-0.6B) | 모델은 SemVer 해당없음 / PRD 모델명, 저장소 리비전 핀 없음 / 공식 main과 로컬 스냅샷 모두 `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | 아래 오프라인 CPU 명령으로 한국어 두 문장과 유한한 1024차원 벡터 확인 | PASS READY-01 직접 실행. READY-02도 한국어 2문장에 대해 (2, 1024), 유한값과 단위 노름을 확인했습니다. 14:47 로컬 가중치 SHA-256 `0437e45c94563b09e13cb7a64478fc406947a93cb34a7e05870fc8dcd48e23fd`가 [공식 모델 파일의 SHA-256](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/blob/main/model.safetensors)과 일치했습니다. AutoRAG 컨테이너의 모델 연결은 PENDING입니다. |

```bash
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 .venv/bin/python -B - <<'PY'
from pathlib import Path
import numpy as np
import torch
from sentence_transformers import SentenceTransformer

revision = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
snapshot = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-Embedding-0.6B/snapshots" / revision
model = SentenceTransformer(
    str(snapshot), device="cpu", local_files_only=True, trust_remote_code=False,
    model_kwargs={"dtype": torch.float32},
)
vectors = model.encode(["임상시험 결과가 자금조달 조건에 영향을 줍니다.", "계약 조건은 공시 원문에서 확인합니다."], normalize_embeddings=True)
assert vectors.shape == (2, 1024) and np.isfinite(vectors).all()
assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
PY
```

## 5. 생성 API | READY-02 RAG-coder

| 항목과 공식 출처 | 최신 안정 / 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [Qwen API](https://help.aliyun.com/en/model-studio/compatibility-of-openai-with-dashscope), [로컬 점검기](../environment/qwen-check) | 원격 서비스라 설치 및 패키지 버전 해당없음 / 대회 지급 모델 설정 / 로컬 점검기 있음 (공식 문서 14:46 조회) | `environment/qwen-check --status`로 설정 확인. 키 등록 후 `environment/qwen-check`에서 인증 응답 본문 유무만 검증 | 16:05 KST 신라젠 정상 UI 요청에서 OpenAI `gpt-6-luna`와 행사 `qwen3.7-plus`가 모두 HTTP 200을 반환했습니다. 선택된 공시 인용과 원문 구간을 재검증했습니다. 14:53 및 15:11의 Qwen 키 미등록은 등록 전 관측입니다. [모델별 실측](evidence/shillajen-model-citations.json). [실행 증거 계약](dev02-execution-evidence.md), [DEV-02 인계](../.scratch/control/dev-02.md) |

## 6. 구현 및 DB 레이아웃 | READY-01 RAG-오케

| 항목과 기준 출처 | 최신 / 고정 / 실설치 | 최소 확인과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [의존 방향과 클린 코드](../AGENTS.md) | 정책 버전 해당없음 / 사용자 확정 / 문서 반영 | `AGENTS.md`에서 도메인 → 외부 의존 금지, 유스케이스와 포트, 어댑터와 진입점 조립, 단일 책임 명명 확인 | PASS 규칙 명시. 앱 구현의 준수 여부는 개발 시작 이후 검사합니다. |
| [DB별 SQL 및 Cypher 배치와 바인딩](../AGENTS.md) | 정책 버전 해당없음 / 사용자 확정 / 5개 디렉터리와 점검 파일 존재 | DuckDB는 `db/duckdb/{queries,migrations}/`, Neo4j는 `db/neo4j/{queries,migrations}/`, 실행 스크립트는 `db/scripts/`. READY-03에서 디렉터리와 바인드 매개변수 스모크 대조 | PASS 14:44에 5개 디렉터리와 [SQL](../db/duckdb/queries/smoke.sql), [Cypher](../db/neo4j/queries/smoke.cypher), [점검 스크립트](../db/scripts/smoke.py)를 확인했습니다. 바인딩은 각각 `?`와 `$probe`입니다. |

## 7. 테스트, 비밀보호 및 운영 | READY-01 RAG-오케

| 항목과 기준 출처 | 최신 안정 / 고정 / 실설치 | 최소 명령과 기대 | 판정, 관측과 남은 조치 |
| --- | --- | --- | --- |
| [pytest](https://pypi.org/project/pytest/), [단위별 TDD와 계층별 테스트](../AGENTS.md) | 9.2.0 / 9.2.0 / 9.2.0 | `.venv/bin/python -m pytest -q -p no:cacheprovider <임시 환경 테스트 파일>`, 산술 단언 1건 통과 | PASS 임시 러너 점검 1 passed. 14:44에 `.venv/bin/python -B -m pytest -q -p no:cacheprovider db/scripts/test_smoke.py`도 1 passed. READY-03은 Neo4j 자격 파일 누락 시 종료 코드 1을 기대한 테스트가 2로 실패한 red, 최소 구현 후 통과한 green, 엔진 결과 추출과 조회 조건을 정리한 refactor를 기록했습니다. 14:50 READY-01이 같은 테스트 1건과 DuckDB 및 인증된 Neo4j 쿼리를 재실행해 두 엔진 모두 42를 확인했습니다. 잘못된 Bolt 자격의 통합 점검은 READY-03에서 AuthError와 종료 1을 확인했습니다. 도메인 단위, 유스케이스 대역, 어댑터 통합, E2E에서 red → green → refactor를 적용합니다. 기준일 당일과 하루 뒤, 인용 누락, 판단 유보는 미구현 테스트 예시입니다. |
| [비밀과 데이터 분리](../AGENTS.md), [Git 제외 규칙](../.gitignore) | 해당없음 / 저장소 정책 / 제외 규칙 적용 | `git check-ignore .env .scratch/control/sessions.json eval/probe corpus/probe`로 4개 경로가 제외되는지 확인 | PASS 4개 일치. DB에는 바인드 값을 사용하고 키와 인증 헤더는 비밀 파일로 취급합니다. 향후 배포물과 영상의 누출 검사는 제출 전 별도 수행합니다. |
| [Windows 감시와 WSL 실행](../environment/session-status), [ENV-03 인계](../.scratch/control/env-observer.md) | 프로젝트 스크립트라 해당없음 / 저장소 파일 / WSL에서 실행 | `environment/session-status`로 네 역할의 마지막 이벤트와 인계 줄 읽기 | PASS 네 역할 로그 조회, Windows 경유 성공은 ENV-03에서 확인. 실시간 활동 여부와 실제 제출 여부는 별도입니다. |
| [imageio-ffmpeg](https://pypi.org/project/imageio-ffmpeg/) | 0.8.2 / 0.8.2 / 0.8.2 | `.venv/bin/python -c "from imageio_ffmpeg import get_ffmpeg_version; print(get_ffmpeg_version())"` | PASS 번들 FFmpeg `n9.0.2-17-g2a571b6068-20260930` 실행. 영상 제작과 제출 승인은 제출관리 단계입니다. |

## 근거 갱신

GOV-01 집계에서 14:53 KST 개발 루트의 잠금 SHA-256, Python 3.12.3, Torch 2.15.0+cpu, Transformers 4.57.6, sentence-transformers 5.7.0을 다시 확인했습니다. 프로젝트 uv 0.13.13의 오프라인 잠금 점검 및 호환 검사는 각각 95개로 통과했고 DB 회귀 테스트는 1건 통과했습니다. `environment/qwen-check --status`는 `NEEDS_KEY`와 종료 코드 3을 반환했습니다. 15:00 최종 채택과 기본 환경 재검증은 위 READY-02 판정을 참고하세요.

14:49 KST에 [READY-02 스택](../.scratch/control/ready-02-stack.md)과 [READY-03 DB](../.scratch/control/ready-03-db.md)를 취합했습니다. READY-02 초안 이후 직접 확인한 프로젝트 uv와 임베딩 결과, READY-03의 확정 DB 경로 및 인증 결과를 우선합니다. 각 담당자가 새 증거를 남기면 READY-01이 해당 행의 실행 위치, 버전, 명령, 결과를 갱신합니다. 호스트와 샌드박스 결과가 다르면 둘 다 보존합니다. 14:39 당시 제한된 셸의 공식 레지스트리 DNS 조회가 실패해 해당 조회에서는 공식 웹 페이지를 사용했습니다. 상태 전환에는 재현 가능한 구동 증거를 사용합니다.

## DATA-07 기준일별 검색과 위험 경로 검증

2026-12-13 KST 총괄 orchestrator가 [같은 30문항의 다섯 방식](benchmark/retrieval-comparison.md)을 대조했습니다. [결정 0018](adr/0018-retrieval-and-risk-paths.md)과 로컬 검증 인계(`.scratch/evidence-evaluation/retrieval/result.md`)를 확인하세요. `bash .scratch/evidence-evaluation/retrieval/recheck`로 원문과 실행 결과를 검산합니다. 그래프를 적용한 재현율은 개발 세트의 채점 대상 24문항에서 100%였습니다. 필수 관계 14개 중 10개가 경로에서 누락됐습니다. 정밀도, 시점 효과와 답변 수락은 별도로 판단합니다.

<a id="decision-index"></a>

## 작업별 결정, 실행 근거와 미결 항목

2026-12-10 KST GOV-01 인계입니다. 총괄의 주 식별자는 [0001 감사 규칙](adr/0001-decision-audit.md), [0002 제품과 원본](adr/0002-product-and-sources.md), [0003 공간과 권한](adr/0003-workspaces-and-authority.md), [0004 기술과 평가](adr/0004-knowledge-and-engineering-principles.md), [0005 계획과 수락](adr/0005-orchestration-and-readiness.md), [0006 로컬 도구](adr/0006-local-workflow.md)의 항목 번호입니다. 출력 ADR 3000과 3006은 각각 공통 감사와 제품 결정을 **제출 업무에 적용한 기록**으로 참조합니다. 작업별 실행 판정과 후속 소유자는 다음과 같습니다.

| 작업과 담당 | 관련 결정 | 확인한 실행 근거 | 미결 항목과 후속 |
| --- | --- | --- | --- |
| ENV-01 총괄 | 0002.01~05, 0003.01~05, 0004.01~04, 0005.01, 0006 | [원본 대조와 해시](../.scratch/control/context-applied.md), [로컬 그래프](../graphify-out/GRAPH_REPORT.md) | 제품 선택은 확정됐습니다. DEV-01에서 사용자의 시작 지시를 수신했습니다. |
| ENV-02 / PLAN-02 RAG-coder | 0003.02, 0005.02~03, [1000 초기 스택 및 검증](adr/1000-python-runtime-and-supply-chain.md), [1001 첫 E2E 근거](adr/1001-retrieval-runtime-and-evidence.md) | [초기 환경 실행](../.scratch/control/result.md), [첫 E2E 계획](../.scratch/control/plan-02-runtime.md) | 초기 계획의 서비스 연결은 DEV-01과 DEV-02에서 실제 요청으로 검증했습니다. |
| ENV-03 RAG-codeer-2 | [2002 감시 경로](adr/2002-wsl-observer-evidence.md) | [Windows 경유 점검](../.scratch/control/env-observer.md) | 마지막 턴과 인계는 조회됐습니다. 실시간 활동 및 완료는 해당 역할의 결과로 확인합니다. |
| ENV-04 해커톤제출관리 | [3003 운영 감시](../../autorag-hackathon-output/2026-12-10/adr/3003-monitor-lifecycle.md), [3006 출력 범위](../../autorag-hackathon-output/2026-12-10/adr/3006-product-and-ops-boundary.md) | [출력 인계](../../autorag-hackathon-output/2026-12-10/HANDOFF.md) | 제출관리자가 운영 상태와 실제 접수를 구분해 갱신합니다. |
| PLAN-01 총괄 | 0002.06, 0003.02, 0005.01~03 | [네 CLI 배정과 14:36 수신](../.scratch/control/riskgraph-cli-plan.md) | 개인 대화 본문 미수신. 도착 시 실제 차이만 해당 기존 티켓에 반영합니다. |
| PLAN-03 RAG-codeer-2 | [2000 공개일과 평가](adr/2000-financial-evidence-and-evaluation.md) | [세 사례의 원문 근거와 채점 설계](../.scratch/control/plan-03-evidence.md) | 신라젠 정정본과 태영건설 개정 이력은 후속 항목입니다. 영풍제지 DART 공식 본문은 [2003.02](adr/2003-product-evidence-graph-and-comparison.md)에서 확인했습니다. |
| PLAN-04 해커톤제출관리 | [3001 마감](../../autorag-hackathon-output/2026-12-10/adr/3001-event-schedule.md), [3002 승인](../../autorag-hackathon-output/2026-12-10/adr/3002-submission-authorization.md) | [제출 상태표](../../autorag-hackathon-output/.scratch/submission/status.md), [폼 첫 화면 확인](../../autorag-hackathon-output/2026-12-10/HANDOFF.md) | 폼 선택 후 필드, 공개 저장소, 설명, 로그인 없이 재생되는 3분 이하 영상, 최종 승인과 접수 증빙은 제출관리자가 확인합니다. |
| READY-01 총괄 | 0003.06, 0004.05~09, 0005.04~06 | 이 문서 1~7장, [Windows 스모크 수신 기록](../.scratch/control/task.md#windows-smoke), [공통 개발 규칙](../AGENTS.md) | 각 담당의 새 결과가 오면 같은 행의 버전, 실행 위치, 상태를 갱신합니다. 제품 TDD는 DEV-01에서 수행했고 PRD 전체 정량평가는 후속 항목입니다. |
| READY-02 RAG-coder | [1000 Python 런타임과 공급망](adr/1000-python-runtime-and-supply-chain.md), [1001 검색 런타임](adr/1001-retrieval-runtime-and-evidence.md) | [스택, 잠금과 임베딩 실측](../.scratch/control/ready-02-stack.md) | Python, 임베딩 및 MinSync 0.7.10을 적용했습니다. Qwen 생성과 AutoRAG 인덱스 freshness는 후속 확인 항목입니다. |
| READY-03 RAG-codeer-2 | [2001.01~07 DB 구동과 TDD](adr/2001-database-runtime-and-verification.md) | [두 DB의 42, 테스트 1건과 이미지 출처](../.scratch/control/ready-03-db.md) | 구동 중인 다이제스트와 현재 태그가 다릅니다. 새 이미지 구동은 2001.03의 보류 사항입니다. |
| READY-04 해커톤제출관리 | [3004 점수 근거](../../autorag-hackathon-output/2026-12-10/adr/3004-score-evidence.md), [3005 자원 검증](../../autorag-hackathon-output/2026-12-10/adr/3005-runtime-resource-readiness.md) | [출력 인계](../../autorag-hackathon-output/2026-12-10/HANDOFF.md) | 설치 결과와 실제 심사 증빙을 따로 검수합니다. Qwen과 AutoRAG 제품 호출 증빙은 제출관리자가 수신 후 판정합니다. |
| GOV-01 총괄, 역할별 자체 확인, Windows 독립 감사 | 0001.01~06, [3000 제출 적용](../../autorag-hackathon-output/2026-12-10/adr/3000-decision-audit.md) | [공통 정본](agents/decision-audit.md), [총괄 ACK](../.scratch/control/acks/orchestrator.json), [전체 인계](../.scratch/control/task.md) | 각 작업자가 자신의 변경에 서명합니다. Windows가 누락, 중복과 근거 불일치를 반환하고 시정 결과를 독립 재검증합니다. |

## AUDIT-01 독립 감사 준비

2026-12-12 KST 총괄이 [ADR 0010](adr/0010-local-audit.md)에 따라 로컬 도구와 격리 검사를 준비했습니다. 개발 루트의 `.scratch/audit/control.md`에서 시작하고 `.scratch/audit/verification/result.md`에서 실행 증거를 확인합니다. 제품 감사는 AUDIT-02에서 한 번의 지시로 전 단계를 실행합니다. 개별 실행도 지원합니다.

## AUDIT-03 시정 확인과 PORT-02 응답 기한

Vercel 소진 중에는 개발 루트에서 `.venv/bin/python -B .scratch/audit/run.py --skip-vercel`을 실행합니다. `.scratch/audit/remediation.md`는 로컬 전용입니다. [공개 복구 절차](../deploy/README.md#기업-목록이-열리지-않을-때)를 확인한 뒤 일반 실행으로 재검증합니다. `npm --prefix frontend test`로 응답 기한과 사용자 취소를 검사합니다.

## PORT-01 공개 분석 점검

2026-12-12 KST 총괄이 [한도와 장애 처리 결정](adr/0011-public-analysis-recovery.md)에 따라 로컬 시뮬레이터의 복구와 공개 서비스의 가용성을 따로 확인했습니다. 운영 경로는 [복구 기준](../deploy/README.md)을 따릅니다. 자체 검증과 독립 감사의 인계는 개발 루트 `.scratch/portfolio-reliability/verification/result.md`에 둡니다.

## DATA-01 공시와 가격 자료

[공시 이력과 거래일 대조 결정](adr/0012-dart-krx-integrity.md)에 따라 `.venv/bin/python -B -m pytest -q db/scripts/test_price_fetch.py db/scripts/test_price_study.py db/scripts/test_history_refresh.py tests/unit/test_price_window.py`로 합성 회귀 시험을 합니다. 실제 자료를 보유한 로컬 환경에서는 `.venv/bin/python -B db/scripts/price_study.py`로 재계산합니다. 가격 및 집계 파일을 Git과 배포에서 제외합니다. 개발자 인계는 `.scratch/dart-krx/verification/result.md`에 있습니다.

## PAGES-01 공시 이력과 사례의 병행 공개

2026-12-12 KST 로컬에서 [정적 배포물](adr/0013-pages-portfolio.md) 8개 파일과 데스크톱 및 모바일의 세 사례를 확인했습니다. 2026-12-23에는 Vercel의 공시 이력 페이지를 대표로 유지하고 Pages를 [함께 공개](release-automation.md#github-pages-병행-공개)하는 방식으로 바꿨습니다. `.venv/bin/python -B -m pytest -q tests/test_pages.py tests/test_release_publisher.py`와 `node --test deploy/history/history.test.mjs`로 배포물과 이력 화면을 확인합니다. Windows 독립 감사는 남았습니다.

## DATA-02 행동 사례와 공시 전후 7거래일

[결정 0014](adr/0014-case-price-linkage.md)에 따라 `.venv/bin/python -B -m pytest -q tests/unit/test_case_filings.py tests/unit/test_price_window.py db/scripts/test_case_prices.py db/scripts/test_price_study.py db/scripts/test_fact_build.py`로 연결 규칙을 확인합니다. 로컬 사실 DB, 수집한 제목과 공시 원문 ZIP, KRX 일별 자료가 있을 때 `.venv/bin/python -B db/scripts/case_prices.py`로 `.scratch/case-prices/report.json`을 생성합니다. 결과는 공시 이후를 포함한 사후 검증용입니다. 공개 이력, 검색과 기준일 답변에는 넣지 않습니다. 로컬 조회표와 전수 재현 명령은 `.scratch/case-prices/verification/result.md`에서 확인합니다.

## DATA-03 정정 공시와 최초제출일

[결정 0015](adr/0015-filing-families.md)에 따른 별도 적재본은 `.scratch/filing-families/facts.duckdb`입니다. 기존 DB와 DATA-02 파일을 보존하려면 기본 적재 명령 대신 로컬 검증 기록 `.scratch/filing-families/verification/result.md`의 재현 절차를 사용하세요. `.venv/bin/python -B .scratch/filing-families/verification/repro.py`로 원문 최초제출일과 대조하고 `bash .scratch/filing-families/verification/recheck`로 별도 적재본을 확인합니다. Windows 독립 감사는 남았습니다.

## DATA-04 정정 전 값과 대체 유보

[결정 0015.06~09](adr/0015-filing-families.md)의 현재 검증 경로는 `.scratch/prior-values/`입니다. 이전 결과를 보존하려면 DATA-03의 재적재와 재검산 절차는 당시 소스에서만 사용하세요. 현재 코드의 확인은 `.venv/bin/python -B -m pytest -q tests/unit/test_filing.py tests/unit/test_table_facts.py db/scripts/test_fact_build.py db/scripts/test_fact_eval.py`로 시작합니다. 로컬 자료가 있으면 `bash .scratch/prior-values/verification/recheck`로 별도 DB와 원문 대조 결과(`.scratch/prior-values/verification/result.md`)를 재검증합니다. 기존 적재본에는 새 판본 규칙이 소급 적용되지 않습니다.

## DATA-05 기준일 답변과 검색 평가 설계

[결정 0016](adr/0016-evidence-evaluation.md)과 [평가 설계](benchmark/evaluation-design.md)에 따라 세트 A의 기존 결과, 별도 사실 DB, 제품 검색을 구분합니다. 설계 당시의 실행 기록(`.scratch/evidence-evaluation/verification/result.md`)은 DATA-05 소스와 입력에 고정돼 있습니다.

## DATA-06 인용 채점과 사실 항목별 판단 유보

[결정 0017](adr/0017-evidence-scoring-and-fact-qualification.md)에 따라 입력과 정답, 실행 결과를 분리했습니다. WSL 개발 루트에 로컬 검증 자료가 있으면 `bash .scratch/evidence-evaluation/implementation/recheck`로 원문, 시점 경계, 순위, 실제 정정 사례와 관련 시험을 다시 대조합니다. `.venv/bin/python -B .scratch/evidence-evaluation/implementation/bench.py`는 별도 적재본에서 정정 전환 3,354쌍을 전수 확인합니다. 원천부터 재현하는 순서와 기존 두 DB의 보존 범위는 구현 인계(`.scratch/evidence-evaluation/implementation/result.md`)에 있습니다.

제품용 DuckDB와 Neo4j는 같은 적재 버전으로 조회했고 390px, 1440px 화면에서 두 날짜의 인용을 확인했습니다. [로컬 채점](benchmark/evaluation-design.md#6-2026-12-12-채점기-검증)의 관련성은 AI 초안입니다. 다섯 방식 비교는 [2026-12-13에 마쳤습니다](benchmark/retrieval-comparison.md). 답변과 화면의 새 판단 표시, Windows 독립 감사는 후속입니다.
