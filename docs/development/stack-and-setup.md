# RiskGraph 개발 환경과 첫 실행

새 개발자는 WSL에서 Python 테스트와 DuckDB 질의를 먼저 실행할 수 있어요. 실제 공시로 분석 화면을 열려면 같은 체크아웃의 원문, Neo4j, AutoRAG 인덱스를 준비합니다. 외부 모델 자격증명은 원문 취득과 그래프 적재 후에 등록해도 됩니다. 아래 명령은 별도 표시가 없으면 **WSL 저장소 루트의 Bash**에서 실행해요.

설치 순서는 다음과 같아요.

1. **빈 체크아웃**에서 Python과 프로젝트 `.venv`를 만들고 DuckDB 스모크 및 키 없는 테스트를 실행합니다.
2. **공시 원문을 직접 적재할 환경**에서는 Docker Engine, Neo4j, AutoRAG Lite 컨테이너와 MinSync를 준비해요. Compose가 띄우는 서비스는 Neo4j입니다. 검색 컨테이너는 2절의 Dockerfile과 상태 디렉터리로 따로 기동합니다.
3. **이미 준비된 WSL**에서는 3절의 활성 스냅샷과 서비스 주소를 확인하세요. React의 사례, 기업 및 스크리너 조회에는 모델 키가 필요하지 않습니다. 실제 질문의 생성 인용까지 확인하려면 4절의 두 제공자 설정이 필요해요.

## 실행 환경과 잠금 기준

2026년 12월 10일 AX-BASE에서 확인한 조합입니다. Python 요구 범위, 패키지 선택과 CPU 인덱스는 [pyproject.toml](../../pyproject.toml), 인터프리터 패치는 [.python-version](../../.python-version), 실제 해석된 버전과 배포물 해시는 [uv.lock](../../uv.lock)에 있습니다. [환경 교체 기록](../adr/1000-python-runtime-and-supply-chain.md)

| 도구 | 확인한 버전 | 제품에서 하는 일 및 공식 출처 |
| --- | --- | --- |
| WSL 2, Ubuntu | Ubuntu 24.04.5 LTS, Linux x86_64, ext4 | Windows에서 Linux 파일 권한과 컨테이너를 사용합니다. [Microsoft WSL](https://learn.microsoft.com/en-us/windows/wsl/basic-commands) |
| CPython, uv | 3.15.3, 0.13.13 | Python 실행, 잠금에 따른 가상환경 재현에 사용해요. [Python](https://www.python.org/downloads/) / [uv](https://docs.astral.sh/uv/guides/projects/) |
| Docker Engine, Compose | 클라이언트와 데몬 29.9.2, Compose 5.6.1 | Linux 컨테이너에서 그래프 DB 및 검색 런타임을 운영합니다. [Docker WSL 연동](https://docs.docker.com/desktop/features/wsl/) / [Compose](https://docs.docker.com/compose/) |
| FastAPI, Uvicorn, Pydantic | 0.166.0, 0.56.0, 2.14.4 | 분석 POST, 준비 상태 GET, 입력 검증을 담당해요. [FastAPI](https://fastapi.tiangolo.com/) / [Uvicorn](https://github.com/Kludex/uvicorn) / [Pydantic](https://docs.pydantic.dev/latest/) |
| Streamlit | 1.68.0 | 기업, 기준일, 질문을 받고 원문, 관계와 실행 영수증을 표시합니다. [Streamlit](https://docs.streamlit.io/get-started) |
| React, TypeScript, Vite | 프런트엔드 의존성은 [package-lock.json](../../frontend/package-lock.json)에 고정 | 사례 탐색과 스크리너를 실행해요. 체크인된 빌드는 FastAPI가 제공합니다. 화면을 고칠 때만 Node와 npm을 사용합니다. |
| DuckDB, Beautiful Soup, pypdf | 2.0.1, 4.15.0, 7.3.1 | 취득한 HTML/PDF에서 문서와 원문 구간을 추출해 로컬 창고에 보존해요. [DuckDB](https://duckdb.org/docs/stable/clients/python/overview) / [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) / [pypdf](https://pypdf.readthedocs.io/en/stable/) |
| Neo4j Community, Python 드라이버 | 서버 2026.10.2, 드라이버 6.4.1 | Bolt로 사례의 시점 관계와 두 단계 근거 경로를 조회합니다. [Neo4j Docker 공식 문서](https://neo4j.com/docs/operations-manual/current/docker/) |
| AutoRAG Librarian, MinSync, Node.js | 2.17.2, 0.7.10, 컨테이너 Node 24.24.0 | Lite가 인덱스를 갱신하고 질의 때 같은 스냅샷 범위에서 BM25로 원문 구간을 찾아요. [AutoRAG 릴리스](https://github.com/Marker-Inc-Korea/AutoRAG/releases/tag/v2.17.2) / [MinSync 릴리스](https://github.com/NomaDamas/MinSync/releases/tag/v0.7.10) |
| OpenAI, 행사 Qwen, HTTPX | 실제 응답 모델 `gpt-6-luna`, `qwen3.7-plus`. HTTPX 0.29.0 | OpenAI Responses가 후보 구간을 고르고, 행사 Qwen이 검증된 구간에서 답변 근거를 선택합니다. API 결과는 요청별 영수증에서 확인해요. [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create/) / [Qwen 호환 API](https://help.aliyun.com/en/model-studio/compatibility-of-openai-with-dashscope) / [HTTPX](https://www.python-httpx.org/) |
| CPU 임베딩 | PyTorch 2.15.0+cpu, Transformers 5.27.0, Sentence Transformers 6.3.0 | Qwen3-Embedding-0.6B는 별도 CPU 시험에서 1024차원 벡터를 생성했습니다. 공개 제품 요청의 임베딩 상태는 `not_used`예요. [모델 카드](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) / [PyTorch](https://pytorch.org/) / [Transformers](https://huggingface.co/docs/transformers/index) / [Sentence Transformers](https://sbert.net/) / [오프라인 시험과 리비전](../implementation-readiness.md) |

Polars, PyArrow, Pyvis는 잠금에 포함되지만 현재 제품 API, 화면, 공시 취득 및 적재 모듈에서 직접 임포트하지 않습니다. 설치 여부는 패키지 버전 명령으로, 개별 요청에서 사용한 검색 방식과 모델은 해당 요청의 `coverage`로 확인합니다. 제공된 잠금의 플랫폼 범위는 Linux x86_64예요. 네이티브 Windows, macOS, ARM과 GPU 변형은 이 조합으로 검증하지 않았습니다.

## 1. 새 체크아웃에서 키 없이 확인

Windows PowerShell에서 `wsl -l -v`로 배포판이 버전 2인지 봅니다. 이 프로젝트에서는 `wsl -d AX-BASE`로 들어갔어요. 다른 설치라면 실제 배포판 이름을 사용하세요. Linux 셸의 `~/` 아래에서 다음 순서로 시작합니다.

```bash
git clone https://github.com/procloudkim/2026-autorag-hackathon.git ~/autorag-hackathon
cd ~/autorag-hackathon
pwd -P
findmnt -T . -n -o FSTYPE
uname -m
cat .python-version
uv --version
uv python install 3.15.3
uv sync --locked --python 3.15.3
uv lock --check --offline
.venv/bin/python -V
.venv/bin/python -B db/scripts/smoke.py duckdb
.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/integration/test_api.py tests/integration/test_ui.py
```

기존 작업 폴더가 있으면 `cd`부터 시작하세요. 확인한 파일시스템과 아키텍처는 `ext4`, `x86_64`입니다. `/mnt/d`는 WSL이 접근하는 Windows 드라이브이며 이 프로젝트의 개발 홈은 `~`에 있어요. uv가 없으면 [공식 설치 안내](https://docs.astral.sh/uv/getting-started/installation/)를 사용합니다. 이 실측은 [uv 0.13.13](https://github.com/astral-sh/uv/releases/tag/0.13.13) 기준이에요. 당시 uv 내장 목록에 Python 3.15.3이 없었던 환경에서는 공식 Astral 배포물과 체크섬을 검증해 설치한 기록이 있습니다. 동일한 Python이 이미 있으면 `uv sync --locked --python /정확한/경로/python3.15`로 지정할 수 있어요. [공급망 기록 1000.07](../adr/1000-python-runtime-and-supply-chain.md)

첫 스모크의 기대값은 `PASS duckdb: engine=DuckDB version=v2.0.1 result=42`입니다. API와 UI 격리 테스트는 점검 시 `16 passed`였어요. 두 테스트 파일은 테스트용 의존성을 주입하므로 유료 모델이나 실행 중인 Neo4j가 필요하지 않습니다. 설치와 잠금을 직접 대조하려면 다음 명령을 사용하세요.

```bash
.venv/bin/python - <<'PY'
import importlib.metadata as md
import tomllib
from pathlib import Path
locked = {p["name"]: p["version"] for p in tomllib.loads(Path("uv.lock").read_text())["package"]}
for name in ("fastapi", "uvicorn", "streamlit", "duckdb", "neo4j", "pydantic",
             "httpx", "torch", "transformers", "sentence-transformers", "pytest"):
    actual = md.version(name)
    print(f"{name} {actual} (lock {locked[name]})")
    assert actual == locked[name]
PY
```

### uv가 Python 3.15.3을 찾지 못할 때

이 프로젝트에서 확인한 대체 경로는 Astral이 배포한 Linux x86_64 GNU용 CPython입니다. 새 체크아웃에서 다음 블록을 실행하면 고정한 SHA-256을 내려받은 파일 전체와 대조하고, 전용 폴더의 인터프리터를 uv에 전달합니다. 릴리스와 자산에 게시된 체크섬은 [Astral 배포 목록](https://github.com/astral-sh/python-build-standalone/releases/tag/20261208)에서 확인할 수 있어요.

```bash
(
  set -eu
  python_home="$PWD/.scratch/onboarding-cpython-3.15.3"
  test ! -e "$python_home"
  install -d -m 700 "$python_home"
  curl --fail --location --proto '=https' --proto-redir '=https' \
    -o "$python_home/cpython.tgz" \
    https://github.com/astral-sh/python-build-standalone/releases/download/20261208/cpython-3.15.3%2B20261208-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
  (cd "$python_home" && sha256sum --check - <<'SUMS'
c2c2993b2596ecab4aeee241a61d3aa52b0420782604b3dfac499c0aa8942323  cpython.tgz
SUMS
  )
  tar -xzf "$python_home/cpython.tgz" -C "$python_home"
  "$python_home/python/bin/python3.15" -V
  uv sync --locked --python "$python_home/python/bin/python3.15"
)
```

2026년 12월 10일 WSL에서 위 자산을 새로 받았을 때 HTTP 200, 33,663,549바이트와 지정한 SHA-256이 일치했습니다. 빈 임시 디렉터리에 푼 인터프리터는 `3.15.3 x86_64`를 반환했고, uv가 이 바이너리로 만든 새 가상환경도 `Python 3.15.3`으로 실행됐어요.

## 2. Neo4j와 AutoRAG 서비스

`docker version`에 Server 정보가 있는지, `docker compose version`이 성공하는지 확인하세요. 이미 운영 중인 호스트라면 `docker compose ps`, `docker ps --filter name=autorag-hackathon`부터 봅니다. 기존 환경에서는 아래 **신규 초기화** 단계를 건너뛰고 각 서비스의 확인 명령을 사용해요.

Compose의 `neo4j:2026.10.2`와 Dockerfile의 `node:24-bookworm-slim`은 태그로 지정돼 있어요. 두 파일은 이미지 manifest digest를 고정하지 않아 같은 태그를 나중에 다시 pull한 이미지의 바이트가 달라질 수 있습니다. 아래 MinSync 및 glibc 실행 파일 묶음에는 별도의 SHA-256 검증을 적용합니다.

**Neo4j 신규 초기화.** 새 볼륨은 첫 기동 때 `~/.config/riskgraph/neo4j-auth`의 `neo4j/비밀번호` 형식을 읽습니다. 아래 예는 새 비밀번호를 터미널에 출력하지 않고 만들어요. 이미 존재하는 파일에는 쓰지 않습니다. 기존 볼륨을 연결하는 경우에는 그 볼륨에 등록된 인증 파일이 필요해요.

```bash
.venv/bin/python - <<'PY'
import os, secrets, stat
from pathlib import Path
d = Path.home() / ".config/riskgraph"
d.mkdir(parents=True, mode=0o700, exist_ok=True)
s = d.lstat()
if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o700:
    raise SystemExit("private directory needs user ownership and mode 0700")
p = d / "neo4j-auth"
try:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
except FileExistsError:
    raise SystemExit("existing credential preserved")
with os.fdopen(fd, "w") as f:
    f.write("neo4j/" + secrets.token_urlsafe(32) + "\n")
PY
RISKGRAPH_UID="$(id -u)" RISKGRAPH_GID="$(id -g)" docker compose up -d neo4j
docker compose ps
.venv/bin/python -B db/scripts/smoke.py neo4j
```

HTTP 7474와 Bolt 7687은 loopback에만 바인딩합니다. 초기화 후 스모크에서 `edition=community result=42`를 확인하세요. 볼륨과 인증 파일이 어긋난 경우 기존 운영자가 보존한 인증 정보를 복구한 뒤 다시 검사합니다. [Compose 정본](../../docker-compose.yml)

**AutoRAG 신규 초기화.** 제품은 이름이 `autorag-hackathon`인 컨테이너에서 CLI를 실행합니다. 호스트의 `corpus/`는 컨테이너 `/corpus`에 읽기 전용으로, 상태는 `/state`에 쓰기 가능하게 연결해요. [Dockerfile](../../environment/Dockerfile)은 Librarian을 설치합니다. 운영 MinSync와 전용 glibc 런처는 상태 경로에서 따로 준비해야 해요. 다음은 **새 체크아웃, 새 상태 디렉터리**를 위한 예입니다. 기존 컨테이너를 공유하는 경우 아래 블록을 실행하기 전에 마운트 원본이 자신의 체크아웃과 같은지 확인하세요.

```bash
docker inspect autorag-hackathon --format '{{range .Mounts}}{{println .Destination .Source .RW}}{{end}}'
```

다음 블록은 같은 이름의 컨테이너나 초기화 중인 디렉터리가 있으면 종료합니다. 다운로드는 공식 Linux x86_64 자산을 사용해요. glibc는 상태 폴더에 풀어 MinSync 프로세스에만 적용합니다.

```bash
(
  set -eu
  if docker container inspect autorag-hackathon >/dev/null 2>&1; then
    echo "Existing AutoRAG container: inspect its mounts and status"
    exit 1
  fi
  state="$PWD/.scratch/autorag-onboarding-state"
  test ! -e "$state"
  install -d -m 700 "$state" "$state/work/.autorag/bin" "$state/home" "$state/config" \
    "$state/tools/minsync-0.7.10" "$state/tools/glibc-2.43-9" "$state/downloads"
  mkdir -p "$PWD/corpus"
  curl --fail --location --proto '=https' --proto-redir '=https' \
    -o "$state/downloads/minsync.tgz" \
    https://github.com/NomaDamas/MinSync/releases/download/v0.7.10/minsync-v0.7.10-x86_64-unknown-linux-gnu.tar.gz
  curl --fail --location --proto '=https' --proto-redir '=https' \
    -o "$state/downloads/libc6.deb" \
    https://deb.debian.org/debian/pool/main/g/glibc/libc6_2.43-9_amd64.deb
  (cd "$state/downloads" && sha256sum --check - <<'SUMS'
874dfc20cc2dc16f807a4cbd234b61e39d69e2988087e906a4ed6b76baec0628  minsync.tgz
3fc8ff537fff1ef5f01e2d4a8d1002f912c06f3e53ef959996422da554eb70b9  libc6.deb
SUMS
  )
  tar -xzf "$state/downloads/minsync.tgz" -C "$state/tools/minsync-0.7.10" minsync
  dpkg-deb -x "$state/downloads/libc6.deb" "$state/tools/glibc-2.43-9"
  cat > "$state/work/.autorag/bin/minsync" <<'SH'
#!/bin/sh
runtime=/state/tools/glibc-2.43-9/usr/lib/x86_64-linux-gnu
exec "$runtime/ld-linux-x86-64.so.2" --library-path "$runtime" /state/tools/minsync-0.7.10/minsync "$@"
SH
  chmod 755 "$state/work/.autorag/bin/minsync"
  docker build -t autorag-hackathon:2.17.2 - < environment/Dockerfile
  docker run -d --name autorag-hackathon --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$state,dst=/state" \
    --mount "type=bind,src=$PWD/corpus,dst=/corpus,readonly" autorag-hackathon:2.17.2
  docker exec autorag-hackathon autorag lite init --search-paths /corpus --workspace /state/work
  .venv/bin/python - "$state/config/config.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
c = json.loads(p.read_text())
c["minSync"].update({"embedder": {"id": "none"}, "sparse": {"id": "none"}, "bm25": {"enabled": True}})
p.write_text(json.dumps(c) + "\n")
PY
)
docker exec autorag-hackathon autorag --version
docker exec autorag-hackathon /state/work/.autorag/bin/minsync --version
docker exec autorag-hackathon autorag lite status --json
```

2026년 12월 10일 WSL에서 두 URL에 직접 GET을 보냈습니다. MinSync 공식 릴리스는 HTTP 200, 139,608,276바이트였고 Debian 패키지는 HTTP 200, 1,870,044바이트였어요. 두 응답 전체의 SHA-256이 위 값과 일치했습니다.

기대 버전은 Librarian `2.17.2`, MinSync `0.7.10`입니다. 새 상태는 아직 공시를 인덱싱하지 않았어요. 위 BM25 설정과 런처를 독립 컨테이너에 적용한 시험에서는 네트워크 없이 샘플 1건을 refresh하고 `method=minsync-bm25`로 검색했습니다. 기본 `lite init` 설정만 사용한 대조군은 sparse 모델을 받으려다 refresh가 실패했어요. `dupey`나 `lightfind`가 없는 이 독립 시험에서는 부가 기능 경고가 있어도 `minsync.ok=true`와 실제 검색 결과를 확인했습니다. [런타임 결정](../adr/1001-retrieval-runtime-and-evidence.md) / [Debian 배포 디렉터리](https://deb.debian.org/debian/pool/main/g/glibc/)

## 3. 공시 취득, 적재, 분석 화면

공식 DART 목록의 URL, 문서 위치와 지문은 [공시 재취득 레시피](../../data/filing-recipe/README.md)에 있어요. 제품용 checkout에서 다음 명령은 공시와 기본 자료를 내려받아 DuckDB, Neo4j 및 AutoRAG를 갱신합니다. 공개 원문 취득에는 OpenDART 목록 API 키가 필요하지 않아요. 아래 기본 명령은 검색 인덱스가 검증되면 제품의 활성 포인터를 갱신합니다. 독립 감사용 작업 디렉터리와 namespace를 사용하는 명령은 같은 절에 있어요.

```bash
.venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --public-filings \
  --as-of '신라젠=2019-07-10' --as-of '태영건설=2023-06-30' --as-of '영풍제지=2023-08-31'
.venv/bin/python - <<'PY'
import json
from pathlib import Path
receipt = json.loads(Path(".scratch/dev03-etl/receipt.json").read_text())
active = json.loads(Path(".scratch/dev03-etl/active.json").read_text())
assert receipt["snapshot"] == active["snapshot"]
print(receipt["status"], receipt["snapshot"], receipt["autorag_refresh"])
PY
```

성공 영수증의 `status`는 `ok`이고 `.scratch/dev03-etl/active.json`이 같은 스냅샷을 가리킵니다. 취득만 분리하려면 `.venv/bin/python -B data/filing-recipe/hydrate.py --output .scratch/dart-filings`를 먼저 실행하고, 위 명령의 `--public-filings` 자리를 `--filings .scratch/dart-filings/as_of/document-inputs.jsonl`로 바꿔요. `after_cutoff` 자료는 평가용으로 분리합니다. [데이터 명세](../../DATA_MANIFEST.md) / [실측과 반례](../graph-etl-results.md)

### 독립 namespace에서 재구축 검증

같은 WSL 저장소와 DB를 사용하면서 제품의 활성 포인터를 유지하려면 새 작업 디렉터리와 namespace를 선택하세요. 처음은 비어 있는 경로에서 실행하며, 반복성 확인을 위해 같은 명령을 두 번째 실행합니다. 결과 영수증에서 `duckdb.created`와 `neo4j.created`의 신규 수가 두 번째에는 모두 0인지 확인해요.

```bash
.venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --public-filings \
  --namespace riskgraph-local-audit --work-dir .scratch/riskgraph-local-audit \
  --as-of '신라젠=2019-07-10' --as-of '태영건설=2023-06-30' \
  --as-of '영풍제지=2023-08-31' --as-of '신라젠=2019-03-18'

RISKGRAPH_REBUILD_RECEIPT=.scratch/riskgraph-local-audit/receipt.json \
  PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/integration/test_rebuild_receipt.py
```

### React 워크스페이스 열기

제품용 활성 스냅샷을 확인한 뒤 다음 명령을 한 터미널에서 실행합니다. 기본 빌드가 `frontend/dist`에 들어 있어 브라우저용 서버와 FastAPI를 이 프로세스 하나로 띄워요.

```bash
PYTHONPATH="$PWD/src" .venv/bin/python -m uvicorn riskgraph.workspace_api:app --host 127.0.0.1 --port 8600
```

브라우저에서 `http://127.0.0.1:8600`을 엽니다. 영풍제지의 8월 18일 담보 공시를 확인하려면 별도 터미널에서 기준일만 바꿔 조회해 보세요. 이 GET 요청은 모델을 호출하지 않습니다.

```bash
curl -fsS http://127.0.0.1:8600/ready
for day in 2023-08-17 2023-08-18; do
  curl -fsSG http://127.0.0.1:8600/api/v1/workspace \
    --data-urlencode 'company=영풍제지' --data-urlencode "as_of=$day" \
    | .venv/bin/python -c 'import json,sys; x=json.load(sys.stdin); print(x["as_of"], [d["document_id"] for d in x["documents"] if d["document_id"]=="DART-20230818000424"])'
done
```

8월 17일에는 빈 목록, 18일에는 `DART-20230818000424`가 나옵니다. 화면에서는 **사례 라이브러리 → 영풍제지 → 유사 활동 스크리닝**으로 이동해 조건과 일치한 공시를 펼칠 수 있어요. 화면 코드를 수정한 경우에만 `(cd frontend && npm ci && npm run build)`로 빌드를 갱신합니다. [워크스페이스 API와 범위](../workspace.md)

### Streamlit 화면과 분석 API 열기

두 터미널을 같은 WSL 체크아웃에 열고 아래 명령을 하나씩 실행합니다. Streamlit은 기본적으로 8000번 분석 API에 요청해요. 기존 API 주소가 다르면 Streamlit을 기동하는 셸에서 `RISKGRAPH_API_URL`을 해당 로컬 주소로 지정합니다.

```bash
PYTHONPATH="$PWD/src" .venv/bin/python -m uvicorn riskgraph.api:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
```

```bash
PYTHONPATH="$PWD/src" .venv/bin/python -m streamlit run src/riskgraph/ui.py --server.address 127.0.0.1 --server.port 8501 --server.fileWatcherType none
```

```bash
curl --fail-with-body -sS http://127.0.0.1:8000/ready
curl -fsS http://127.0.0.1:8501/_stcore/health
```

설치 검증 기록에서 `/ready`는 `status=ready`, 문서 36개, 원천 캡처 88개와 스냅샷 ID를 반환했고 UI는 `ok`였습니다. 브라우저에서 `http://127.0.0.1:8501`를 열어 영풍제지, 2023-08-31을 선택하고 “담보계약의 조건은 무엇인가요?”를 물어보세요. 같은 API를 직접 사용할 때는 아래 명령을 실행합니다. 키를 등록한 환경에서는 해당 분석에 외부 모델 호출 비용이 발생할 수 있어요.

```bash
curl --fail-with-body -sS http://127.0.0.1:8000/analyze \
  -H 'Content-Type: application/json' \
  -d '{"company":"영풍제지","cutoff":"2023-08-31","question":"담보계약의 조건은 무엇인가요?"}' \
  | .venv/bin/python -c 'import json,sys; x=json.load(sys.stdin); print("cards",len(x["cards"])); print({k:v.get("status") for k,v in x["coverage"].items() if isinstance(v,dict)})'
```

`coverage`에서 단계별 상태를 확인해요. 실제 모델 사용 증거는 요청 및 응답 모델, HTTP 상태와 시각, 선택한 구간에 대한 원문 대조가 함께 있는 개별 영수증입니다. [응답 검증 계약](../dev02-execution-evidence.md) / [실제 두 모델의 공시 인용 영수증](../evidence/shillajen-model-citations.json)

## 4. 선택적 인증과 문제 해결

개인 설정 디렉터리 `~/.config/riskgraph`는 WSL 사용자 소유 0700, 키와 제공자 JSON은 0600으로 보관합니다. 편집 전에 `umask 077`을 설정하고 본인의 비밀관리 도구나 로컬 편집기를 사용하세요. 자격증명은 Git 작업 트리, 명령 인자, 셸 히스토리와 출력에 남기지 않습니다.

| 용도 | 필요한 파일과 확인 방법 |
| --- | --- |
| OpenAI 근거 선택 | 승인받은 본인의 API 키를 `openai.key` 한 줄에 보관해요. [어댑터](../../src/riskgraph/adapters/openai_extraction.py)는 공식 Responses API를 사용합니다. 제품의 실제 분석 영수증에서 상태를 확인하세요. |
| 행사 Qwen 답변 생성과 근거 인용 | 주최 측이 허용한 전용 주소와 모델을 `provider.json`의 `base_url`, `model`에 저장합니다. 현재 검증 모델은 `qwen3.7-plus`예요. 기존 파일이 있다면 제공자가 발급한 설정과 일치하는지 본인이 확인합니다. WSL 대화형 터미널에서 `environment/qwen-setup`으로 키를 숨김 입력하고 `environment/qwen-check --status`로 로컬 준비 상태를 확인하세요. `--status`를 생략하면 인증 요청 1회가 발생합니다. [점검기](../../environment/qwen-check) |
| OpenDART 공시 목록 대조 | `dart.key`는 [공시 목록 수집기](../../db/scripts/disclosure_index.py)와 [단일 접수번호 점검기](../opendart-disclosure-check.md)에서 공식 목록을 다시 조회할 때 사용해요. 커밋된 시장 목록 조회와 공개 DART 원문 재취득은 키 없이 가능합니다. 단일 점검의 과거 HTTP 302 기록과 [6개 시장 목록 질의 결과](../../db/seed/opendart-disclosure-index.json)는 별개의 실행입니다. |

**분석 키가 없을 때의 결과**도 재현할 수 있어요. 적격 원문과 두 단계 경로가 있으면 서비스가 먼저 근거 카드를 만듭니다. OpenAI 키가 없거나 선택한 원문을 대조할 수 없으면 Qwen 상태는 `not_run_no_verified_selection`이고 원문 및 관계를 표시해요. OpenAI 인용은 검증됐으나 Qwen 키가 없으면 Qwen 상태는 `unverified_missing_key`입니다. 모델이 고른 원문이 없을 때 화면은 서버가 질문과 가까운 순서로 추린 원문을 세 개까지 보여 줍니다. 적격 원문이 없거나 유효한 그래프 경로를 확인하지 못하면 생성 단계에 들어가기 전에 판단을 유보합니다. [분석 유스케이스](../../src/riskgraph/application/analysis.py)

| 증상 | 확인과 복구 |
| --- | --- |
| Python을 못 찾거나 잠금과 버전이 다름 | `pwd -P`, `.python-version`, `uv --version`, `.venv/bin/python -V`를 차례로 확인합니다. Linux x86_64와 공식 배포본을 선택하고 `uv sync --locked`로 복원해요. |
| Docker 소켓 오류 또는 Bolt 연결 지연 | WSL에서 `docker version`의 Server와 배포판의 Docker 통합을 확인하세요. `docker compose ps`에서 Neo4j가 healthy가 되면 인증 파일 소유권을 확인하고 DB 스모크를 다시 실행합니다. |
| `GLIBC_2.43` 또는 MinSync가 없음 | 컨테이너 전용 런처의 절대 경로로 버전을 확인하고 상태 마운트, 공식 자산 지문과 라이브러리 경로를 대조하세요. |
| Lite가 성공처럼 보이는데 근거 0건 | `lite status --json`과 ETL 영수증의 `autorag_refresh`, 검색 응답의 `results`, `method`, `unsearched`를 함께 보세요. `/corpus` mount의 원본 checkout과 활성 스냅샷 경로를 대조하고 제품 ETL을 다시 실행합니다. |
| 원문 체크섬 불일치 또는 API 503 | 레시피의 공식 원문 URL과 등록 지문, 영수증 및 활성 포인터를 확인하세요. 원문 변경은 별도 데이터 버전으로 검토합니다. DB 스모크 성공 뒤에도 `/ready`의 실제 문서와 캡처 수를 확인해야 합니다. |
| 모델 단계 `unverified_*` | 제공 권한, WSL 파일 소유자와 0600, 디렉터리 0700, 모델 ID 및 제공자 설정을 확인합니다. 네트워크 접근이 가능할 때 개인 자격으로 점검하고, 보고에는 단계의 상태와 HTTP 코드만 남겨요. |

여기서 재검증한 범위는 기존 WSL의 잠금, DB 읽기와 API/UI 준비 상태, 독립 상태의 AutoRAG 샘플 검색, 키 없는 API/UI 테스트입니다. 모든 패키지 다운로드부터 두 공급자의 유료 응답까지 새 시스템 한 대에서 연속 실행한 검증은 남아 있습니다.
