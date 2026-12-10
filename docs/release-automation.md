# RiskGraph GitHub 검증과 WSL 배포

WSL에서 개발자가 편집하는 폴더는 `~/autorag-hackathon`이에요. 게시기는 원격 main을 기반으로 별도 Git 인덱스를 만들고 추가 및 수정만 커밋합니다. 개발자의 작업 브랜치와 인덱스는 그대로 사용할 수 있어요. GitHub 저장소는 `procloudkim/2026-autorag-hackathon`입니다.

## 시작과 확인

Git 담당자가 확인한 원격 기준 커밋을 인자로 전달합니다. 동일한 작업 폴더에서 한 게시기만 실행돼요.

```bash
cd ~/autorag-hackathon
bash environment/start-release-publisher <확인된-main-기준선-SHA>
tail -f ~/.local/state/riskgraph-publisher/events.jsonl
```

당일 보조 감시는 같은 시작 명령 끝에 `--standby`를 붙여 실행해요. 사용자 전용 임시 시스템 서비스의 수명은 2026년 12월 10일 17:40 KST까지입니다. 주 서비스가 inactive 또는 failed인 동안만 기존 게시기 `--once`를 실행하고 동일한 Git 잠금을 확보합니다. 제출 확인이나 `~/.local/state/riskgraph-publisher/PAUSE` 파일을 감지하면 두 서비스의 작업이 중단돼요. 운영자가 일시정지할 때는 먼저 `touch ~/.local/state/riskgraph-publisher/PAUSE`를 실행합니다. 재개하려면 운영자가 표시 파일을 해제한 후 주 서비스와 당일 보조 감시를 시작해요.

두 번 연속 동일한 변경을 확인한 뒤 게시해요. 기록 동기화 담당자는 `environment/sync-records.py`로 검토 가능한 사본을 `records/`에 준비합니다. 게시기는 허용한 경로만 선별하고 Git 인덱스에 실제 담긴 파일 크기, 파일 형식, 자격 증명 패턴 및 변경 유형을 재검사합니다. 삭제나 이름 변경이 나타나면 해당 경로를 보고하고 대기해요.

## PR과 검증

게시기는 작업 브랜치에 푸시하고 열린 PR을 재사용합니다. PR의 실제 HEAD SHA에서 `RiskGraph CI`와 `riskgraph-verify`가 성공해야 병합해요. 기준 main이 바뀌거나 실패를 수정하면 같은 브랜치에 새로운 커밋을 추가해 다시 검증합니다. 합치는 순간 GitHub에 기대 HEAD SHA를 함께 전달합니다.

CI는 WSL과 같은 CPython 3.15.3 GNU 아카이브를 공식 SHA-256으로 검증하고 uv 0.13.13으로 잠금 환경을 설치합니다. 당시 uv의 내장 배포 목록에서 3.15.3을 찾지 못한 원격 실행 이력을 반영했어요. CI는 비밀값 없이 격리된 Neo4j 서비스, DuckDB, pytest와 Python 의존성 경계를 검사합니다. 원문의 개별 주장, Qwen 호출, 제출 영상은 별도 제품 평가 대상이에요. 빨간 CI는 GitHub Actions 해당 실행의 로그와 로컬 게시기 상태에 남습니다. 작업자가 실패를 수정하면 게시기가 변경 내용을 다시 검사합니다.

## 로컬 배포

main의 병합 SHA에서 다시 CI를 통과하면 `riskgraph-<SHA>` 아티팩트가 생성됩니다. 게시기는 리비전, 체크섬과 소스 파일별 Git blob을 비교한 뒤 별도 버전 디렉터리에 Python 환경을 동기화하고 DuckDB 읽기 쿼리를 실행해요. API가 있는 버전은 해당 배포본에서 FastAPI를 가져와 OpenAPI의 POST /analyze 계약도 확인합니다. CI의 제품 테스트, ETL 원문과 그래프 검증, 사용자 제출은 각각의 근거로 판정합니다. 최종 검수한 영상과 정적 페이지는 각각 바이트 수와 SHA-256을 고정해 별도 비공개 배포물에 담아요. 성공한 버전의 정보는 `~/.local/share/riskgraph/releases/current.json`에서 확인합니다. 배포 기록에 서비스 프로세스의 시작 여부와 사용자 제출은 포함되지 않습니다.

## 데모 페이지

CI는 `docs/index.html`과 `docs/media/riskgraph-demo.mp4` 원본 및 복사본을 검증하고, `riskgraph-demo-<SHA>`에 `index.html`과 `media/riskgraph-demo.mp4`만 저장합니다. 공개 승인 후 Git 담당자는 배포물 ZIP과 두 파일의 해시를 원격 main과 대조해요. 두 파일을 담은 독립 Git 브랜치 `codex/demo-pages`의 루트가 Pages 원본입니다. 공개 담당자는 이 브랜치의 두 파일을 다시 검사한 뒤 저장소 공개 설정과 Pages 연결을 수행해요. 배포 후에는 로그인 없이 HTML 응답, 영상의 범위 요청과 전체 파일 해시를 확인합니다.

원격 가시성이 공개로 바뀌면 담당자가 `python3 environment/release-publisher.py --baseline <확인된-main-기준선-SHA> --enable-public`을 실행해요. 검증한 기존 저장소, green main, 원격 Pages 브랜치 SHA와 자동 브랜치 삭제 해제 상태가 일치하면 사용자 전용 공개 모드 파일을 생성합니다. 이후 일반 변경도 동일한 비밀 검사, 삭제 차단, SHA별 CI와 종료 시각으로 관리해요.

제출관리의 `STATUS.json`에서 제출 확인을 관측하거나 2026-12-10 17:40 KST에 도달하면 게시기가 멈춥니다. 작업 상태는 `~/.local/state/riskgraph-publisher/state.json`에 보존합니다. 권한 문제가 나오면 Git 담당자가 Windows GitHub CLI의 기존 계정과 workflow 범위를 확인합니다. 검사 실패는 해당 변경 담당자가 수정해요.
