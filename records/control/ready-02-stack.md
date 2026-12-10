State: RUNTIME_PROMOTED_WITH_SERVICE_BLOCKERS

# READY-02 앱 스택과 공급망

2026-12-10 14:42 KST, RiskGraph 환경 준비. PRD §12, pyproject.toml 및 uv.lock을 대조했습니다. 목표는 WSL Ubuntu 24.04, Linux x86_64, Python 3.12, CPU입니다. 아래 설치 및 실행 결과는 Codex 샌드박스 관측입니다. WSL 호스트에서는 동일 명령과 별도 로컬 TCP 확인이 필요합니다.

## MECE 체크리스트

- [x] **Python 패키지 해석 및 설치 반영** 직접 16개와 개발 2개의 설치 버전이 잠금 버전과 일치하고 모두 임포트됐습니다. `uv sync --check --locked --offline --no-cache`는 95개 점검 후 변경 불필요, `uv pip check --python .venv/bin/python --offline --no-cache`는 호환 성공. 이 턴에서 설치나 잠금 변경을 수행하지 않았습니다.
- [ ] **런타임 및 네이티브 도구** WSL 호스트의 Python 보안 업데이트 상태, uv, Node, Compose, 운영 컨테이너 이미지 및 MinSync 바이너리 버전을 확인합니다. 운영 환경에서 버전 변경은 기존 환경 담당자와 조율합니다.
- [ ] **로컬 실행** ASGI 요청, DuckDB 쿼리, Arrow/Parquet, CPU Torch는 통과. Uvicorn TCP 및 Streamlit 헬스는 소켓 생성 권한을 가진 기존 WSL 호스트에서 검증합니다. DuckDB는 프로젝트 Python 패키지로 사용 준비됐습니다.
- [ ] **검색 및 모델 아티팩트** 현 운영 AutoRAG MCP 검색은 응답했습니다. 컨테이너 내 MinSync 버전과 임베딩 모델 리비전, 앱에서 사용할 검색 경로, 로컬 CPU 임베딩을 검증합니다.
- [ ] **외부 인증** Qwen은 기존 등록 도구로 사용자 키 등록 후 인증 호출이 필요합니다. 원천 접근의 경우 공개 KRX 원문과 DART API처럼 인증이 필요한 경로를 구분합니다. 이번 턴에 원문 다운로드나 원천 인증을 수행하지 않았습니다. Neo4j 서버와 DB 폴더 및 인증 스모크는 READY-03 소관입니다.
- [ ] **구현 단위와 구조** 첫 단위부터 기준일 필터, 근거 ID 검증과 판단 유보를 실패 테스트로 재현하고 최소 구현 후 리팩터링합니다. 도메인과 유스케이스는 프레임워크 및 DB 드라이버와 분리하고, API/UI와 검색·그래프·LLM 연결은 어댑터에 둡니다. 입출력 경계에서 검증하고 함수와 이름은 한 가지 책임이 드러나게 작성합니다. SQL과 Cypher는 각각 `queries/duckdb/`, `queries/neo4j/`, 실행 및 운영 스크립트는 `scripts/`로 관리하는 안이며 READY-03과 폴더 배치를 맞춥니다.

## 직접 및 개발 의존성

공식 PyPI 릴리스 이력을 웹으로 확인했습니다. 셸에서 PyPI JSON 접근은 DNS 해석 단계에서 실패했습니다. 아래 최신 값은 공개 안정 릴리스와 현재 선언 범위를 대조한 값입니다. 새 도구 조합의 전체 의존성 재해석은 수행하지 않았습니다. 잠금 조합의 Linux x86_64/Python 3.12 호환성은 설치 및 임포트로 확인했습니다.

| 배포명 | 선언 범위의 최신 안정 후보 | 잠금 = 설치 | 차이 및 출처 |
| --- | --- | --- | --- |
| beautifulsoup4 | 4.15.0 | 4.15.0 | [PyPI](https://pypi.org/project/beautifulsoup4/#history) |
| defusedxml | 0.7.1 | 0.7.1 | 0.8.0rc 계열 제외. [PyPI](https://pypi.org/project/defusedxml/#history) |
| duckdb | 2.0.1 | 2.0.1 | 2.0.2 및 2.1.0 개발판 제외. [PyPI](https://pypi.org/project/duckdb/#history) |
| fastapi | 0.166.0 | 0.166.0 | [PyPI](https://pypi.org/project/fastapi/#history) |
| httpx | 0.29.0 | 0.29.0 | 1.0 개발판 제외. [PyPI](https://pypi.org/project/httpx/#history) |
| neo4j | 6.4.1 | 6.4.1 | Python 드라이버. [PyPI](https://pypi.org/project/neo4j/#history) |
| polars | 2.2.0 | 2.2.0 | [PyPI](https://pypi.org/project/polars/#history) |
| pyarrow | 26.0.1 | 26.0.1 | [PyPI](https://pypi.org/project/pyarrow/#history) |
| pydantic | 2.14.4 | 2.14.4 | [PyPI](https://pypi.org/project/pydantic/#history) |
| pypdf | 7.3.1 | 7.3.1 | [PyPI](https://pypi.org/project/pypdf/#history) |
| pyvis | 0.3.2 | 0.3.2 | [PyPI](https://pypi.org/project/pyvis/#history) |
| sentence-transformers | 5.7.0 | 5.7.0 | 공개 최신 6.3.0은 <6 범위 밖. [PyPI](https://pypi.org/project/sentence-transformers/#history) |
| streamlit | 1.68.0 | 1.68.0 | [PyPI](https://pypi.org/project/streamlit/#history) |
| torch | 2.15.0+cpu | 2.15.0+cpu | PyPI 공개 버전 2.15.0, 프로젝트는 공식 CPU 인덱스의 cp312 Linux x86_64 빌드 사용. [PyPI](https://pypi.org/project/torch/#history), [공식 CPU 인덱스](https://download.pytorch.org/whl/cpu/torch/) |
| transformers | 4.57.6 | 4.57.6 | 공개 최신 5.27.0은 <5 범위 밖. [PyPI](https://pypi.org/project/transformers/#history), [4.57.6](https://pypi.org/project/transformers/4.57.6/) |
| uvicorn | 0.56.0 | 0.56.0 | [PyPI](https://pypi.org/project/uvicorn/#history) |
| imageio-ffmpeg | 0.8.2 | 0.8.2 | 개발 도구. [PyPI](https://pypi.org/project/imageio-ffmpeg/#history) |
| pytest | 9.2.0 | 9.2.0 | 개발 도구. [PyPI](https://pypi.org/project/pytest/#history) |

잠금 SHA-256은 `8f27e847d594cda76205b180c298bf5637cee5a329c8a229568feec094c99997`입니다. 18개 직접 및 개발 항목에 해시가 있는 wheel 항목을 확인했습니다. 설치 메타데이터와 동작은 확인했으며 다운로드 당시 해시 검증 로그는 확보하지 못했습니다. 의존성 추가가 필요해지면 담당자 한 명이 공식 PyPI 또는 프로젝트의 명시적 공식 CPU 인덱스에서 패키지 이름과 게시자, Python 및 플랫폼 태그, 배포 해시와 제공되는 provenance를 확인하고 uv.lock을 갱신합니다. WSL에서는 검토한 잠금으로 `uv sync --locked`를 실행합니다.

## 주요 도구와 아티팩트

| 항목 | 공식 기준 | 직접 관측 및 남은 확인 |
| --- | --- | --- |
| Python | 3.12.16은 현재 프로젝트 범위의 최신 확인판이며 upstream 보안 소스 릴리스입니다. [Python.org](https://www.python.org/downloads/release/python-31216/) | 시스템 및 가상환경 3.12.3. Ubuntu noble-security 설치 및 후보 패키지가 3.12.3-1ubuntu0.18로 일치합니다. 아래 ABI 확인을 참고하세요. |
| uv | 0.13.13. [PyPI](https://pypi.org/project/uv/#history) | 0.13.8. 현재 잠금 점검 통과. |
| Node.js | 26.15.0 LTS. [Node.js](https://nodejs.org/en/blog/release/v26.15.0/) | 호스트 도구로 노출된 셸 CLI 26.13.1. 컨테이너 런타임 버전은 미확인. |
| Docker Compose | 5.8.1. [Docker 릴리스](https://github.com/docker/compose/releases/tag/v5.8.1) | CLI 5.6.1, `docker compose config -q` 통과. Docker 소켓 접근 거부. |
| AutoRAG Lite | 공식 GitHub Latest v2.17.2. [AutoRAG 릴리스](https://github.com/Marker-Inc-Korea/AutoRAG/releases/tag/v2.17.2) | Dockerfile은 `@autorag/librarian@2.17.2` 선언. 운영 MCP로 격리 확인 문구 검색 1건, stale 및 dupey 누락 경고. `docker exec`가 거부되어 실제 이미지 다이제스트 및 패키지 버전 미확인. |
| MinSync | 공식 GitHub Latest v0.7.10. docs.rs에서 열린 게시 페이지는 0.4.7이므로 crates.io 최신판은 별도 확인 필요. [MinSync 릴리스](https://github.com/NomaDamas/MinSync/releases/tag/v0.7.10), [docs.rs](https://docs.rs/crate/minsync/latest) | 운영 컨테이너의 실제 바이너리 버전 미확인. WSL에서 컨테이너의 실제 바이너리 경로와 버전 확인 후 릴리스 해시 대조. |
| 임베딩 | Qwen 공식 Qwen3-Embedding-0.6B, safetensors, 기본 1024차원, Transformers 4.51 이상. [모델 카드](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B), [공식 파일](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B/blob/main/model.safetensors) | 샌드박스 기본 HF 캐시에 config, 가중치, tokenizer 미검출. 운영 컨테이너나 별도 모델 경로의 캐시 상태는 미확인. 담당자가 공식 공개 리비전과 가중치 SHA-256을 고정하고 원격 코드 실행 없이 오프라인 CPU 1문장 임베딩의 리비전과 shape를 확인합니다. |

## 직렬화 가능한 실행 증거

```json
{
  "direct_and_dev_imports": {"passed": 18, "failed": 0, "all_match_lock": true},
  "uv_locked_check": {"installed_packages_checked": 95, "would_change": false},
  "fastapi_httpx_asgi": {"http_status": 200, "body": {"ok": true}},
  "uvicorn_tcp": {"socket_create": "permission_denied", "errno": 1},
  "streamlit_tcp": "unverified",
  "polars_arrow_parquet": {"rows": 2},
  "duckdb_in_memory": {"sum": 3},
  "torch_cpu": {"sum": 3, "cuda": null},
  "autorag_mcp": {"ok": true, "results": 1, "stale": true, "diagnostics": ["stale-index", "duplicate-scan-failed"]},
  "embedding_default_cache": {"config.json": false, "model.safetensors": false, "tokenizer.json": false},
  "qwen_status": "NEEDS_KEY",
  "source_authentication": "unverified"
}
```

재현은 `.venv/bin/python`에서 배포 버전을 `importlib.metadata.version`으로 읽고 모듈을 임포트한 뒤, FastAPI 임시 `/healthz`에 `httpx.ASGITransport`로 요청합니다. 숫자 1과 2를 담은 Polars 프레임을 Arrow/Parquet 메모리 버퍼로 넘겨 DuckDB의 `from_parquet(...).aggregate('sum(n)').fetchall()` 결과를 확인합니다. DuckDB 2.0의 Relation에서 기존 `fetchone()` 호출은 실패했고 `fetchall()`로 재실행해 통과했습니다. FastAPI TestClient 경로는 이 환경에서 완료되지 않아 ASGITransport로 별도 확인했습니다. WSL 호스트에서는 임시 헬스 앱을 Uvicorn과 Streamlit에서 각각 루프백으로 기동해 HTTP 200을 확인한 뒤 종료합니다. AutoRAG는 ENV-02의 격리 확인 문구를 동일하게 검색했고, Qwen은 `environment/qwen-check --status`만 실행했습니다.

## 후속 실측 및 메이저 버전 채택 판단

WSL 호스트 설치 담당자가 95개 wheel 해시 대조, `uv sync --locked --offline`, DuckDB 2.0.1 `SELECT 42` 및 한국어 임베딩 성공을 보고했습니다. Windows 측 공식 PyPI JSON 확인 결과는 sentence-transformers 6.3.0과 transformers 5.27.0입니다. 위의 초기 캐시 미검출 상태는 아래 재검증으로 갱신합니다.

- **상한의 근거** 저장소에 커밋 이력이 없어 최초 작성 의도는 확인할 수 없습니다. 기존 sentence-transformers 5.7.0의 설치 메타데이터도 transformers 5.x를 허용합니다. 새 sentence-transformers 6.3.0 공식 선언은 Python >=3.10, torch >=2.2, transformers >=5.0,<6입니다. Transformers 5.27.0의 PyTorch 기본 요구 수준은 >=2.6이므로 현재 Torch 2.15.0+cpu와 선언상 맞습니다. 따라서 프로젝트의 두 상한이 새 조합을 제외하지만 상한을 뒷받침하는 런타임 충돌 증거는 없습니다. [Sentence Transformers 태그의 pyproject.toml](https://raw.githubusercontent.com/huggingface/sentence-transformers/v6.3.0/pyproject.toml), [Transformers 태그의 setup.py](https://raw.githubusercontent.com/huggingface/transformers/v5.27.0/setup.py)
- **실제 전이 의존성 차이** Transformers 5.27.0은 huggingface-hub >=2.4,<3, tokenizers >=0.23.1,<0.24 및 kernels >=0.19.1,<0.20을 요구합니다. 현재는 각각 0.36.2, 0.22.2, 미설치이므로 두 wheel만 교체하는 것으로는 설치가 성립하지 않습니다. 격리된 전체 해석에 이 전이 변경을 포함하고 Torch CPU 핀을 유지해야 합니다. [Transformers 태그의 setup.py](https://raw.githubusercontent.com/huggingface/transformers/v5.27.0/setup.py)
- **격리 설치 시도** `uv venv --offline --no-cache --python /usr/bin/python3 /tmp/riskgraph-ready02.rz19wy/venv`로 격리 환경을 만들었습니다. 원래 uv 캐시는 읽기 전용이라 잠금용 임시 파일 생성이 거부됐습니다. 캐시의 인덱스와 wheel 메타데이터를 /tmp에 복사한 뒤 `uv pip install --offline --no-deps --python /tmp/riskgraph-ready02.rz19wy/venv/bin/python 'sentence-transformers==6.3.0' 'transformers==5.27.0'`로 후보 wheel의 캐시 유무를 확인했습니다. 후보 둘의 버전 해석은 됐으나 Transformers 5.27.0 wheel 본체가 캐시에 없어 설치가 중단됐습니다.
- **공식 레지스트리 접근** 같은 두 핀으로 `uv pip install --no-cache --no-deps --index-url https://pypi.org/simple --python /tmp/riskgraph-ready02.rz19wy/venv/bin/python`을 실행했으나 샌드박스 DNS 해석에 실패했습니다. 동일 명령의 샌드박스 외 실행은 자동 승인 정책의 `sandbox_approval: false`로 거부됐습니다. 후보 실행 및 전체 의존성 해석 결과는 미확보이며 런타임 호환 여부는 아직 판단할 수 없습니다.
- **기존 조합 직접 재검증** 동일 Qwen3-Embedding-0.6B 스냅샷 `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`을 오프라인으로 CPU에 로드했습니다. `local_files_only=True`, `trust_remote_code=False`, `normalize_embeddings=True`로 한국어 두 문장을 인코딩했습니다. `{"shape":[2,1024],"finite":true,"norm":[1.0,1.0],"torch":"2.15.0+cpu"}`. `uv pip check --offline --no-cache --python .venv/bin/python`에서 95개 호환 성공입니다.

**채택 상태** 최신 조합의 격리 검증이 완료되지 않아 pyproject.toml, uv.lock 및 .venv는 기존 5.7.0 / 4.57.6 조합을 유지합니다. 공식 wheel에 접근 가능한 기존 WSL 실행 경로에서 프로젝트 설정과 잠금을 임시 폴더에 복제해 두 후보만 올리고, 전이 의존성과 해시를 검토한 뒤 같은 CPU Torch 및 스냅샷으로 위 검증을 통과하면 프로젝트 반영이 가능합니다.

## Python ABI 및 프로젝트 uv

- **Python** 2026-12-10 공식 안정판 3.15.3, 3.12 계열 upstream 3.12.16. WSL의 `apt-cache policy python3.12`에서 설치 및 후보가 모두 `3.12.3-1ubuntu0.18`이며 noble-security가 해당 빌드를 제공함을 확인했습니다. OS 기본 Python은 그대로 사용합니다. `pyproject.toml`의 `<3.13`은 초기 프로젝트 편의 제한이라는 사용자 확인을 반영합니다. 라이브러리 호환성은 별도 근거로 판단합니다. [Python 3.15.3](https://www.python.org/downloads/release/python-3153/), [Python 3.12.16](https://www.python.org/downloads/release/python-31216/)
- **ABI 실증 범위** 공식 CPU 인덱스에 `torch-2.15.0+cpu-cp315-cp315-manylinux_2_28_x86_64.whl`이 실제 게시돼 있습니다. 현재 Python 3.12 환경을 유지하며, CPython 3.15에서 PyArrow, DuckDB 및 나머지 전이 의존성을 포함한 전체 해석과 임포트는 아직 검증하지 않았습니다. [PyTorch 공식 CPU 인덱스](https://download.pytorch.org/whl/cpu/torch/)
- **uv 0.13.13** GitHub 공식 고정 배포본은 `uv-x86_64-unknown-linux-gnu.tar.gz`, 공식 릴리스 자산 SHA-256은 `f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9`입니다. Codex 셸의 해당 GitHub 배포 URL 접근 시 `curl (6) Could not resolve host: github.com`이 발생했고 로컬 배포본도 발견하지 못했습니다. 배포본의 실제 SHA 대조, 신규 바이너리 설치 및 실행은 미완료입니다. 기존 uv 0.13.8의 `uv sync --check --locked --offline --no-cache`는 95개 패키지를 확인하고 변경 불필요를 반환했습니다. [공식 릴리스](https://github.com/astral-sh/uv/releases/tag/0.13.13), [공식 자산 SHA](https://github.com/astral-sh/uv/releases/expanded_assets/0.13.13)

공식 아카이브를 사용할 수 있는 기존 WSL 실행 경로에서는 먼저 SHA-256을 대조합니다. 검증된 아카이브의 uv 실행 파일을 Git에서 제외되는 프로젝트 경로 `.scratch/tools/uv/0.13.13/uv`에 두고, 명시적 경로로 `--version`과 `sync --check --locked --offline --no-cache`를 실행합니다. 이때 `sha256sum uv.lock`의 실행 전후 값도 대조합니다.

## 15:00 KST 최종 런타임 전환

공식 uv 0.13.13 아카이브의 SHA-256을 직접 대조한 뒤 프로젝트 전용 바이너리를 실행했습니다. 내장 및 당시 Astral 기본 메타데이터에서 3.15.3을 찾지 못해 공식 Python Build Standalone 20261208 x86_64 GNU stripped 아카이브의 URL과 자산 SHA-256 `c2c2993b2596ecab4aeee241a61d3aa52b0420782604b3dfac499c0aa8942323`을 로컬 매니페스트에 고정하고 uv로 설치했습니다. 배포본은 프로젝트 관리 경로에 설치했고 OS Python 바이너리 SHA-256은 전후 동일합니다. [Astral Python 배포 자산](https://github.com/astral-sh/python-build-standalone/releases/expanded_assets/20261208)

`.scratch/runtime/py315/`에서 후보 lock과 별도 가상환경에 공식 PyPI 및 PyTorch CPU 인덱스 패키지 105개를 설치했습니다. 사용자가 전달한 기존 95개 버전의 cp315/pure/abi3 wheel 가용성을 바탕으로 후보를 구성했고, 실제 설치에서 CPU Torch 2.15.0+cpu, DuckDB 2.0.1, PyArrow 26.0.1을 유지했습니다. 새 임베딩 조합에 필요한 허브 및 토크나이저가 함께 갱신됐습니다. 후보 통과 후 `.python-version`, `pyproject.toml`, `uv.lock`을 함께 반영하고 `.venv`를 검증된 가상환경에 연결했습니다. 새 잠금 SHA-256은 `842798ec1f5775a85ee66192e85b824eb0ea77e100c39322f203c48437f830dc`입니다.

- 프로젝트 uv의 `lock --check --offline --no-cache`, `sync --check --locked --offline --no-cache`, `pip check --offline --no-cache --python .venv/bin/python` 통과. `uv run --no-sync python --version` 및 `.venv/bin/python`은 3.15.3입니다.
- DuckDB 바인딩 쿼리 및 Arrow/Parquet 합계는 각각 42. 로컬 Neo4j Community 2026.10.2에서 인증된 읽기 쿼리는 42. 후보 DB 회귀 테스트는 1건 통과.
- FastAPI/Uvicorn과 Streamlit 실제 루프백 HTTP는 각각 200. Streamlit AppTest 통과.
- 동일 Qwen 스냅샷 `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`에서 기본 bfloat16 로딩은 노름 허용오차를 통과하지 못했습니다. CPU 모델 로딩에 `model_kwargs={"dtype": torch.float32}`를 명시하자 한국어 두 문장 모두 유한한 `(2, 1024)` 벡터와 노름 `[1.0, 1.0]`을 반환했습니다. 제품 구현의 CPU 임베딩 스모크에도 이 설정을 사용합니다.

재현 증거는 `.scratch/runtime/py315/smoke.py`와 `.scratch/runtime/py315/promoted-smoke.log`입니다. Neo4j는 `.venv/bin/python db/scripts/smoke.py neo4j`로 재현합니다. 전환 전 `.venv` 디렉터리와 `pyproject.toml`, `uv.lock`을 `.scratch/runtime/rollback-py312/`에 보존했고 해당 Python은 3.12.3으로 실행됩니다. 복구할 때는 프로젝트 `.venv` 심볼릭 링크를 해제한 뒤 백업 디렉터리를 원래 `.venv` 위치로 이동하고 두 선언 파일을 복원한 다음 신규 `.python-version`을 제거합니다. 이 순서로 이전 실행 스크립트의 경로도 함께 복원됩니다. Qwen 생성 API와 원천 인증은 이번 런타임 전환의 로컬 검증에서 다루지 않았습니다.

## GOV-01 담당 자체 확인

[1000 Python 런타임 및 공급망](../../docs/adr/1000-python-runtime-and-supply-chain.md)과 [1001 검색 런타임 및 실제 증거](../../docs/adr/1001-retrieval-runtime-and-evidence.md)에 ENV-02, PLAN-02, READY-02 실질 결정을 식별했습니다. [구현 준비 색인](../../docs/implementation-readiness.md#decision-index)에서 실제 인계와 결과를 연결합니다. `git check-ignore -v .venv`는 심볼릭 링크에 대해 루트 Git 제외 규칙을 확인했습니다.

15:01 이후 공식 PyPI JSON에서 uv 0.13.13, Sentence Transformers 6.3.0, Transformers 5.27.0, Torch 2.15.0, DuckDB 2.0.1, PyArrow 26.0.1, FastAPI 0.166.0, Neo4j Python 드라이버 6.4.1, Streamlit 1.68.0을 확인했습니다. 프로젝트 설치는 CPU Torch 2.15.0+cpu이며 신규 버전 차이로 인한 잠금 변경은 없었습니다. 암시적 기본 Python 3.15.3, 설치 비교 및 호환 검사 105개를 재확인했습니다. `docker exec autorag-hackathon npm list -g --depth=0 @autorag/librarian`에서 2.17.2, 컨테이너 MinSync 실행 경로에서 0.7.9를 관측했습니다. Qwen 상태는 NEEDS_KEY입니다. Windows의 독립 감사와 역할별 자체 확인은 구분합니다.

### MinSync 0.7.10 후보 판정

공식 Linux GNU 아카이브를 끝까지 받아 SHA-256 `874dfc20cc2dc16f807a4cbd234b61e39d69e2988087e906a4ed6b76baec0628`과 대조했습니다. 첫 다운로드는 curl 28로 중단됐고 나머지 범위를 공식 URL에서 이어받았습니다. `.scratch/tools/minsync/0.7.10/minsync --version`에서 `GLIBC_2.43 not found`, `readelf --version-info`에서 2.43 요구를 확인했습니다. `getconf GNU_LIBC_VERSION`은 WSL 2.39, 기존 운영 컨테이너 2.36을 반환했습니다. 해당 릴리스의 공식 Linux 자산 목록에는 GNU x86_64 하나만 있습니다. 운영 경로의 `minsync --version`은 0.7.9입니다. 최신 후보 검색이나 교체는 수행하지 않았습니다. [1001.03~06](../../docs/adr/1001-retrieval-runtime-and-evidence.md)

### MinSync 운영 런처 전환 및 추가 수신 증거

사용자가 전달한 기존 실제 경로는 컨테이너 `/state/work/.autorag/bin/minsync`의 0.7.9였고 bare 실행은 GLIBC_2.43 요구로 실패했습니다. 런처를 직접 읽어 `/state/tools/glibc-2.43-9/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2` 및 같은 라이브러리 경로를 사용하는 구조를 확인했습니다. Windows FastAPI 및 Streamlit HTTP 200, AutoRAG success/stale=false와 부가기능 duplicate-scan-failed 경고는 사용자 전달 검증으로 기록합니다.

운영 이미지와 동일한 이미지에서 네트워크를 차단하고 운영 도구 및 인덱스 마운트를 읽기 전용으로 했습니다. 동일 glibc 런처 형태로 공식 0.7.10이 실행됐습니다. 합성 인덱스에서 0.7.10이 0.7.9 데이터를 읽고 증분 갱신했으며 0.7.9도 갱신된 인덱스를 읽었습니다. 운영 설정은 dense와 sparse 모두 none, BM25 multilingual이었습니다. 운영 인덱스의 사본에서 기존 및 후보 BM25 표식 질의의 JSON 결과가 동일했습니다.

전송 바이너리 해시를 컨테이너 안에서 재검증하고, 운영 `/state/work/.autorag/bin/minsync --version`이 0.7.10을 반환하도록 기존 glibc 런처의 바이너리 경로를 원자적으로 교체했습니다. 이전 런처는 `minsync.ready02-0.7.9`, 이전 바이너리는 기존 `/state/tools/minsync-0.7.9/minsync` 위치에 보존했습니다. 복구는 같은 런처 디렉터리에서 기존 백업을 임시 파일로 복사한 뒤 해당 런처 위치로 원자적으로 이동하는 방식입니다.

전환 후 MCP에서 표식 1건을 검증했습니다. 직접 관측한 상태는 success와 stale=true이며 stale-index 진단에 parser-changed가 포함됐습니다. duplicate-scan-failed 경고도 남았습니다. Windows가 앞서 전달한 stale=false와는 시점이 다릅니다. 이번 전환에서 운영 인덱스 refresh는 수행하지 않았습니다. [1001.07~10](../../docs/adr/1001-retrieval-runtime-and-evidence.md)

### 외부 후보 캐시 인계

외부 WSL 후보 캐시는 공식 네트워크 장애에 대비한 예비 경로입니다. 요청 조합은 외부 캐시 수령을 기다리는 동안 개발 루트의 격리 시험을 거쳐 이미 전환됐습니다. 최신 보완 지시 후 직접 대조한 기본 환경은 uv 0.13.13, Python 3.15.3, Torch 2.15.0+cpu, Transformers 5.27.0, Sentence Transformers 6.3.0이며 잠금 SHA-256도 1000.12의 전환 기록과 일치합니다. 외부 후보를 읽거나 복제할 필요가 없어 추가 다운로드와 재설치는 실행하지 않았습니다. [1000.17](../../docs/adr/1000-python-runtime-and-supply-chain.md)
