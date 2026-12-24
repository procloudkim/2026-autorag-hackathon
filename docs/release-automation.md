# RiskGraph GitHub 검증과 WSL 배포

WSL에서 개발자가 편집하는 폴더는 `~/autorag-hackathon`이에요. 게시기는 원격 main을 기반으로 별도 Git 인덱스를 만들고 추가 및 수정만 커밋합니다. 개발자의 작업 브랜치와 인덱스는 그대로 사용할 수 있어요. GitHub 저장소는 `procloudkim/2026-autorag-hackathon`입니다.

## 해커톤 당시 게시기 시작과 확인

아래 게시기는 2026-12-10에 종료됐습니다. 이후 정적 사이트를 갱신할 때는 [GitHub Pages 병행 공개](#github-pages-병행-공개)를 따릅니다.

Git 담당자가 확인한 원격 기준 커밋을 인자로 전달합니다. 동일한 작업 폴더에서 한 게시기만 실행돼요.

```bash
cd ~/autorag-hackathon
bash environment/start-release-publisher <확인된-main-기준선-SHA>
tail -f ~/.local/state/riskgraph-publisher/events.jsonl
```

당일 보조 감시는 같은 시작 명령 끝에 `--standby`를 붙여 실행해요. 사용자 전용 임시 시스템 서비스의 수명은 2026년 12월 10일 23:59 KST까지입니다. 주 서비스가 inactive 또는 failed인 동안만 기존 게시기 `--once`를 실행하고 동일한 Git 잠금을 확보합니다. 제출 확인이나 `~/.local/state/riskgraph-publisher/PAUSE` 파일을 감지하면 두 서비스의 작업이 중단돼요. 운영자가 일시정지할 때는 먼저 `touch ~/.local/state/riskgraph-publisher/PAUSE`를 실행합니다. 재개하려면 운영자가 표시 파일을 해제한 후 주 서비스와 당일 보조 감시를 시작해요.

두 번 연속 동일한 변경을 확인한 뒤 게시해요. 기록 동기화 담당자는 `environment/sync-records.py`로 검토 가능한 사본을 `records/`에 준비합니다. 게시기는 허용한 경로만 선별하고 Git 인덱스에 실제 담긴 파일 크기, 파일 형식, 자격 증명 패턴 및 변경 유형을 재검사합니다. 삭제나 이름 변경이 나타나면 해당 경로를 보고하고 대기해요.

## PR과 검증

게시기는 작업 브랜치에 푸시하고 열린 PR을 재사용합니다. PR의 실제 HEAD SHA에서 `RiskGraph CI`와 `riskgraph-verify`가 성공해야 병합해요. 기준 main이 바뀌거나 실패를 수정하면 같은 브랜치에 새로운 커밋을 추가해 다시 검증합니다. 합치는 순간 GitHub에 기대 HEAD SHA를 함께 전달합니다.

CI는 WSL과 같은 CPython 3.15.3 GNU 아카이브를 공식 SHA-256으로 검증하고 uv 0.13.13으로 잠금 환경을 설치합니다. 당시 uv의 내장 배포 목록에서 3.15.3을 찾지 못한 원격 실행 이력을 반영했어요. CI는 비밀값 없이 격리된 Neo4j 서비스, DuckDB, pytest와 Python 의존성 경계를 검사합니다. 원문의 개별 주장, Qwen 호출, 제출 영상은 별도 제품 평가 대상이에요. 빨간 CI는 GitHub Actions 해당 실행의 로그와 로컬 게시기 상태에 남습니다. 작업자가 실패를 수정하면 게시기가 변경 내용을 다시 검사합니다.

## 로컬 배포

main의 병합 SHA에서 다시 CI를 통과하면 `riskgraph-<SHA>` 아티팩트가 생성됩니다. 게시기는 리비전, 체크섬과 소스 파일별 Git blob을 비교한 뒤 별도 버전 디렉터리에 Python 환경을 동기화하고 DuckDB 읽기 쿼리를 실행해요. API가 있는 버전은 해당 배포본에서 FastAPI를 가져와 OpenAPI의 POST /analyze 계약도 확인합니다. CI의 제품 테스트, ETL 원문과 그래프 검증, 사용자 제출은 각각의 근거로 판정합니다. 최종 검수한 영상과 정적 페이지는 각각 바이트 수와 SHA-256을 고정해 별도 비공개 배포물에 담아요. 성공한 버전의 정보는 `~/.local/share/riskgraph/releases/current.json`에서 확인합니다. 배포 기록에 서비스 프로세스의 시작 여부와 사용자 제출은 포함되지 않습니다.

## GitHub Pages 병행 공개

[결정 4005.05](adr/4005-public-release.md)에 따라 검증 사례 세 건, 검색 평가, 영상과 DART 이력을 [GitHub Pages](https://procloudkim.github.io/2026-autorag-hackathon/)에서 함께 제공합니다. README의 맨 앞에서 연결하는 화면은 Vercel의 [공시 이력 페이지](https://riskgraph-history.vercel.app/)입니다. 저장된 KRX 가격과 연구 자료, 감사 기록은 어느 쪽에도 올리지 않습니다.

### 같은 배포물 재현

저장소 루트에서 아래 명령을 실행하고 브라우저로 http://127.0.0.1:4182/2026-autorag-hackathon/ 을 엽니다. 이미 사용 중인 포트는 다른 번호로 바꿀 수 있어요. 빌드는 새 디렉터리에만 씁니다.

```bash
.venv/bin/python -B -m pytest -q tests/test_pages.py tests/test_release_publisher.py
node --test deploy/history/history.test.mjs
preview=$(mktemp -d)
python3 -B environment/build-pages.py "$preview/2026-autorag-hackathon"
python3 -m http.server 4182 --bind 127.0.0.1 --directory "$preview"
```

첫 화면과 영상은 고정한 길이와 SHA-256을 검사합니다. 첫 화면을 고치면 `environment/release-publisher.py`와 `.github/workflows/riskgraph.yml`에 적힌 값도 함께 바꿉니다. `history/`에는 `index.html`, `style.css`, `app.js`, `history.mjs`, `comparison.svg`, `data.json`만 들어갑니다. 이력은 허용된 필드, 날짜 범위와 접수번호를 검사합니다.

### 매일 갱신

[history-refresh](../.github/workflows/history-refresh.yml)를 매일 06:30(한국 시각)에 예약했습니다. GitHub가 예약한 작업을 몇 시간 늦게 시작할 때가 많습니다.

1. 공개 중인 `data.json`을 받아 전날까지의 공시를 더합니다. 기존 공시가 하나라도 빠지거나 바뀌면 멈춥니다. 이어서 새 공시의 본문을 받아 금액이나 비율 같은 주요 내용을 읽습니다. 읽지 못한 공시는 칸을 비워 두고 다음 갱신 때 다시 읽어요([결정 4003.13](adr/4003-public-disclosure-history.md)). 저장소의 `data.json`에 목록을 더해 커밋할 때는 먼저 `db/scripts/filing_sizes.py`의 `fetch`와 `fill`을 실행합니다. 저장소에서 빈칸인 공시는 공개 자료에서도 빈칸이 되기 때문이에요.
2. Vercel의 공시 이력 페이지를 배포합니다.
3. 갱신한 파일을 저장소의 검토된 파일과 대조하고, 같은 자료로 Pages 묶음 8개 파일을 만듭니다.
4. `pages` 작업이 그 묶음을 GitHub Pages에 올립니다.

Vercel을 먼저 배포하므로 3번이나 4번이 실패해도 이력 페이지는 갱신됩니다. Vercel과 Pages에 올라간 `data.json`은 같은 파일이어야 합니다.

### 처음 공개할 때

1. `github-pages` 환경의 배포 허용 브랜치에 main을 더합니다.
2. PR을 병합하고 main의 CI가 통과하면 `history-refresh`를 수동으로 한 번 실행합니다.
3. `pages` 작업이 성공하면 저장소의 Settings → Pages에서 [게시 원본을 GitHub Actions로](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) 바꿉니다. 게시 원본이 브랜치라는 이유로 거절되면 먼저 바꾸고 실패한 작업만 다시 실행합니다.
4. 두 주소의 `data.json` 해시가 같은지 봅니다. 1440px와 390px에서 순위, 기업 검색, 세 사례, 영상을 확인합니다. 영풍제지의 합계는 기준일이 8월 17일이면 12,791,667주, 8월 18일이면 13,256,667주여야 합니다.

### 되돌리기

Pages만 되돌릴 때는 `github-pages` 환경에서 main을 빼고, 게시 원본을 이전에 쓰던 `codex/demo-pages` 브랜치의 루트로 바꿔 다시 빌드합니다. 이어서 워크플로의 `pages` 작업과 README의 둘째 링크를 PR로 되돌립니다. 이력 페이지의 화면까지 되돌리려면 `deploy/history`의 변경을 되돌리는 커밋을 병합하고 `history-refresh`를 다시 실행합니다.

## 해커톤 게시기 종료 기록

원격 가시성이 공개로 바뀌면 담당자가 `python3 environment/release-publisher.py --baseline <확인된-main-기준선-SHA> --enable-public`을 실행해요. 검증한 기존 저장소, green main, 원격 Pages 브랜치 SHA와 자동 브랜치 삭제 해제 상태가 일치하면 사용자 전용 공개 모드 파일을 생성합니다. 이후 일반 변경도 동일한 비밀 검사, 삭제 차단, SHA별 CI와 종료 시각으로 관리해요.

제출관리의 `STATUS.json`에서 제출 확인을 관측하거나 2026-12-10 23:59 KST에 도달하면 게시기가 멈춥니다. 처음 종료 시각은 제출 마감인 17:40이었고, 마감 뒤 공개 앱 갱신을 발행하려고 사용자 결정으로 같은 날 23:59까지 연장했어요. 작업 상태는 `~/.local/state/riskgraph-publisher/state.json`에 보존합니다. 권한 문제가 나오면 Git 담당자가 Windows GitHub CLI의 기존 계정과 workflow 범위를 확인합니다. 검사 실패는 해당 변경 담당자가 수정해요.
