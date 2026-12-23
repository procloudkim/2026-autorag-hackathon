# 공개 앱 운영

**이 앱은 2026-12-23에 중단했습니다.** 요청과 결과를 담던 비공개 Blob 저장소가 정지되어 질문 접수가 503 오류로 끝났습니다. 지금 `https://riskgraph-live.vercel.app/`으로 들어오면 [이동 설정](live-redirect/vercel.json)에 따라 [공시 이력 페이지](https://riskgraph-history.vercel.app/)가 열립니다. 질문 앱을 다시 열려면 저장소를 복구하고, 아래 절차대로 앱을 배포한 뒤 WSL 서비스를 켭니다. 앱을 배포하면 이동 설정이 풀리고, 같은 주소에서 질문 앱이 다시 열립니다. [결정 기록](../docs/adr/4005-public-release.md)

아래는 앱을 다시 열 때의 구성과 절차입니다. 새로 조립한 앱으로 배포하는 단계는 아직 실행하지 않았습니다.

공개 앱은 Vercel 프로젝트 `theday/riskgraph-live`에서 제공합니다. 화면은 [frontend/](../frontend/)에서 빌드한 리서치 워크스페이스 하나예요. 로컬에서 FastAPI가 직접 응답할 때와 공개 주소에서 Vercel 함수가 응답할 때 같은 번들을 씁니다. 예전의 질문 폼 페이지는 더 이상 배포하지 않습니다.

**웹 페이지와 분석 서버는 따로 운영합니다.** Vercel 배포가 성공해도 화면에 자료가 나오려면 WSL의 작업자와 루프백 API, Docker의 데이터 서비스가 실행 중이어야 해요. 전송 규약은 `vercel/lib/v1.mjs`와 그 테스트(`vercel/v1.test.mjs`)가 기준이고, 응답 형태는 [워크스페이스 안내](../docs/workspace.md)와 같습니다.

## 요청 경로

| 순서 | 구성 | 위치 | 하는 일 |
| --- | --- | --- | --- |
| 1 | 브라우저 | [frontend/](../frontend/) 빌드 결과 | `/api/v1/...`을 같은 출처로 호출합니다. 202를 받으면 정해진 간격으로 다시 묻습니다. |
| 2 | Vercel 함수 | [vercel/api/v1/](vercel/api/), 로직은 `vercel/lib/v1.mjs` | 입력을 검사하고, 캐시에 있으면 바로 답합니다. 없으면 요청을 비공개 Blob에 적고 202를 돌려줘요. |
| 3 | 비공개 Blob 우편함 | Vercel 프로젝트에 연결된 Blob 저장소 | 상태, 캐시, 대기 요청, 결과를 JSON으로 보관합니다. 상태와 캐시는 2일, 나머지는 1일 뒤 만료돼요. |
| 4 | WSL 작업자 | [wsl/worker.mjs](wsl/worker.mjs), 로직은 `wsl/worker-core.mjs` | 밖으로 나가는 연결만 사용해 대기 요청을 가져오고, 결과를 Blob에 씁니다. 외부에서 WSL로 들어오는 포트는 열지 않습니다. |
| 5 | 루프백 워크스페이스 API | WSL의 `127.0.0.1:18081`, 앱은 `riskgraph.workspace_api:app` | 활성 스냅숏에서 읽기 모델과 캐시 경계일(`/api/v1/boundaries`)을 만들고 질문 분석을 실행합니다. |

함수와 작업자는 같은 `vercel/lib/v1.mjs`에서 매개변수 정규화와 캐시 키를 계산합니다. `deploy/vercel` 아래 코드는 `deploy/wsl`을 가져오지 않고 루프백 주소도 담지 않아요. 예전 질문 폼이 쓰던 `api/analysis.js`와 `public/cases.js`는 코드만 남아 있고, 지금 화면은 호출하지 않아요.

## 파일 구성

| 경로 | 내용 | 배포 여부 |
| --- | --- | --- |
| `vercel/api/v1/*.js` | 여섯 개의 함수 파일. 실제 Blob 우편함을 `createHandlers`에 묶기만 합니다. | Vercel |
| `vercel/lib/v1.mjs` | 매개변수 정규화, 구간(bucket), 캐시 키, 입력 검사, 함수 처리 로직. 함수와 작업자가 함께 씁니다. | Vercel과 WSL |
| `vercel/lib/mailbox.mjs` | Blob 우편함(`read`, `write`, `list`, `del`). | Vercel과 WSL |
| `vercel/api/analysis.js`, `vercel/lib/request.mjs`, `vercel/public/cases.js` | 예전 질문 경로와 그 입력 검사. | Vercel과 WSL |
| `wsl/worker-core.mjs` | 작업자 로직. Blob, 네트워크, Python, 타이머를 직접 쓰지 않고 모두 주입받아서 테스트에서 그대로 실행됩니다. | WSL |
| `wsl/worker.mjs` | 진입점. 실제 우편함, 루프백 `fetch`, Python 실행기, 사용량 장부(`.scratch/public-worker/usage.sqlite`), 반복 간격을 연결합니다. | WSL |
| `wsl/public_ask.py` | `POST /api/v1/ask` 응답을 공개 항목만 남겨 출력합니다. 질문 본문은 결과에 넣지 않아요. | WSL |
| `wsl/public_result.py` | 예전 경로의 `/analyze` 응답을 예전 결과 형태로 바꿉니다. | WSL |
| `dev/serve.mjs`, `dev/fs-mailbox.mjs` | 로컬 시뮬레이터와 파일 우편함. | 배포하지 않음 |

## 캐시된 조회와 유료 분석

| 요청 | 종류 | 처리 |
| --- | --- | --- |
| `GET /api/v1/companies`, `workspace`, `screener`, `cases` | 캐시된 읽기 모델. 모델을 호출하지 않습니다. | 작업자가 시작할 때, 매시간, 그리고 스냅숏 실행 ID가 바뀔 때 미리 계산해 둡니다. 캐시에 있으면 200으로 바로 답해요. 없으면 202를 받고, 화면이 같은 GET을 최대 60초 동안 반복합니다. 작업자가 쉬는 중이면 신호를 30초마다 확인하므로 미리 계산하지 않은 조합의 첫 응답은 30초 넘게 걸릴 수 있어요. 한 번 일하면 120초 동안은 1.8초 간격으로 확인합니다. |
| `POST /api/v1/ask` | 유료 분석. 근거가 있으면 OpenAI와 Qwen을 호출합니다. | 접수하면 202와 임의 ID를 돌려주고, 화면이 `POST /api/v1/result`로 최대 300초 동안 결과를 묻습니다. |

기준일은 공개일 경계 구간으로 묶어 캐시합니다. 같은 구간 안의 날짜는 한 번 계산한 본문을 함께 쓰고, 함수가 응답의 `as_of`만 요청한 날짜로 바꿔요. 근거가 없는 시점의 질문은 모델을 호출하지 않고 판단 유보로 끝납니다.

## 한도

- **접수 간격**: 유료 분석은 20초 구간마다 대기 요청을 한 건만 둡니다. 같은 구간에 다른 요청이 대기 중이면 HTTP 429와 `Retry-After: 20`을 돌려줘요. 작업자가 그 요청을 끝내고 지우면 같은 구간에도 다시 접수되므로, 비용의 상한은 아래의 동시 실행 한 건과 하루 상한입니다.
- **동시 실행**: 작업자는 유료 분석을 한 번에 한 건만 실행합니다. 그동안에도 읽기 요청은 계속 처리해요.
- **하루 상한**: 유료 분석은 UTC 하루 80건입니다. 상한을 넘으면 결과 조회가 429로 끝납니다.
- **한도에서 제외하는 요청**은 두 모델의 호출 기록이 모두 비어 있고 상태값으로 실행 생략이 확인된 경우입니다. 예를 들어 기준일까지 적격 근거가 없으면 제외합니다. 시간 초과, 작업자 실패, 알 수 없는 상태는 응답을 잃기 전에 외부 요청이 전송됐을 수 있으므로 1건을 유지합니다. 이 건수는 실제 청구액을 뜻하지 않습니다.
- **읽기 계산**: 캐시에 없어 작업자가 새로 계산하는 읽기는 하루 3,000건까지입니다. 미리 계산하는 읽기는 여기에 넣지 않아요. 캐시에 없는 같은 조회를 여러 방문자가 동시에 요청해도 함수 인스턴스 하나는 대기 요청과 신호를 한 번씩만 쓰고, 같은 조회를 5초 안에 다시 물으면 아무것도 쓰지 않습니다.
- **만료**: 접수 후 180초 안에 작업자가 시작하지 못한 분석은 만료 안내로 끝나요. UTC 자정에 하루 집계가 바뀌어도 이전 요청이 만료될 때까지 중복 실행 방지 기록을 남깁니다.
- **입력**: 기업은 활성 스냅숏의 목록 안에서만, 질문은 2,000자까지 받습니다. 알 수 없는 매개변수는 422로 거절합니다.

## 기업 목록이 열리지 않을 때

공개 운영 담당자 중 해당 프로젝트와 연결된 Blob 저장소를 볼 수 있는 사람이 복구를 맡습니다. 접근 권한이 없는 경우 프로젝트 소유자에게 장애 시각, HTTP 상태, 마지막 정상 상태 게시 시각만 인계합니다. 결제와 플랜 변경은 자동으로 진행하지 않습니다.

로컬 개선판은 기업 목록이 비어 있거나 누락된 응답에도 재시도 버튼을 표시합니다. 첫 화면에서 **다시 시도**를 누르면 기업 목록을 다시 조회합니다. 질문은 제출하지 않습니다. 별도 공시 이력 검색과 녹화 데모는 분석 서버가 응답하지 않을 때도 사용할 수 있어요.

1. WSL에서 `curl -qfsS --max-time 5 http://127.0.0.1:18081/ready`와 같은 포트의 `/api/v1/companies`를 확인합니다. 적재 식별자 두 개가 일치하는지 대조합니다. 준비 상태만으로 Neo4j나 모델까지 검증할 수 없습니다.
2. 공개 기업 목록에 503과 “요청 보관소에 연결할 수 없습니다”가 함께 나오면 상태와 캐시를 읽는 경로, 요청을 맡기는 경로를 확인합니다. WSL에 설정한 보관소에서 상태 파일의 메타데이터를 얻더라도 본문 읽기가 실패할 수 있습니다. 접근이 차단됐으면 프로젝트의 저장소 상태와 접근 권한을 먼저 확인하세요. 토큰, 요청 헤더, 원본 예외는 출력하지 않습니다.
3. 본문 읽기 403과 `store is blocked`가 확인되면 프로젝트 소유자가 Usage와 한도 알림에서 **해당 Blob 항목**과 제한 시각을 확인합니다. 한도 초과가 확인되면 중복 조회를 보류합니다. [Vercel Blob Hobby 안내](https://vercel.com/docs/vercel-blob/usage-and-pricing#hobby)에 따르면 30일 대기 후 다시 사용할 수 있어요. [Hobby 플랜](https://vercel.com/docs/plans/hobby#hobby-billing-cycle)에는 정해진 청구 주기가 없습니다. 계정에 표시된 해제 시점을 기록하고 다음 달 1일로 가정하지 않습니다. 앱 자체의 UTC 일일 한도와 별개입니다.
4. 한도 초과가 확인되지 않거나 안내된 기간이 지나도 403이면 프로젝트와 비공개 저장소 연결, 배포 환경과 WSL의 접근 범위를 확인합니다. 계속 차단되면 소유자에게 오류 분류와 시각만 전달해 공급자 확인을 요청합니다. 이 절차에서 키 교체, 유료 전환, 외부 문의 발송, 서비스 재시작은 하지 않습니다.
5. 본문을 읽을 수 있게 되면 작업자가 복구 이후 게시한 상태의 시각이 15분 이내인지 확인합니다. 공개 기업 목록 GET 200과 로컬의 두 적재 식별자 일치, 1440px와 390px에서 신라젠 2019-07-10, 태영건설 2023-06-30, 영풍제지 2023-08-31 각각의 기업 선택, 기준일과 공시 목록 표시를 확인합니다. 질문을 제출하지 않습니다. 하나라도 확인하지 못하면 운영 복구를 보류합니다.

**상시 가동 시 주의할 점**이 있어요. [현재 작업자](wsl/worker-core.mjs)는 유휴 상태에서도 30초마다 신호를 읽고 원활히 연결되면 5분마다 상태를 씁니다. 30일 내내 이 간격으로 돌면 단순 계산으로 신호 조회 약 86,400회, 상태 게시 약 8,640회입니다. [Hobby 포함량](https://vercel.com/docs/vercel-blob/usage-and-pricing)은 Simple Operations 10,000회와 Advanced Operations 2,000회입니다. 캐시와 실행 시간에 따라 실제 집계가 달라집니다. 상태 게시만으로도 한도를 넘을 수 있으므로 복구 후 운영 시간을 정하기 전에 Usage를 대조하세요. 감사의 공개 검사 생략은 별도 작업자를 멈추지 않습니다.

## WSL 쪽이 멈췄을 때 사용자에게 보이는 것

| 상황 | 응답 | 화면 |
| --- | --- | --- |
| 작업자가 상태를 한 번도 올리지 않음 | 503 "분석 서버가 아직 준비되지 않았습니다." | 오류 배너 |
| 마지막 상태 기록이 15분보다 오래됐거나 15분 넘게 미래 시각임 (작업자는 루프백 API가 응답할 때만 5분마다 갱신) | 503 "분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요." | 오류 배너 |
| 작업자가 멈춘 직후 15분 이내 | 캐시된 조회는 200. 캐시에 없는 조회와 질문은 202 뒤에 답이 오지 않습니다. | 60초(조회) 또는 300초(질문) 뒤 "분석 서버 응답이 늦어지고 있습니다. 잠시 후 다시 시도하세요." |
| 루프백 API만 실패 | 캐시된 조회는 15분 동안 200. 캐시에 없는 조회는 작업자가 남긴 오류 기록이 30초 이내면 그 문구와 함께 503이고, 그 뒤의 요청은 다시 대기열에 넣습니다. 작업자가 상태를 갱신하지 못하므로 15분 뒤에는 위의 503으로 바뀌어요. 작업자를 시작할 때부터 API가 없으면 상태를 올리지 않고 30초에서 60초마다 다시 시도합니다. | 오류 배너 |

오류와 시간 초과에서는 "0건"이나 "표시할 문서가 없습니다" 같은 빈 결과 문구를 그리지 않습니다. 판단 유보는 200 응답의 본문이 그렇게 말할 때만 표시해요. 화면은 열리는데 자료가 오지 않으면 아래 두 서비스와 준비 상태 주소부터 확인하세요.

## 배포 절차

모든 명령은 WSL 저장소 루트에서 실행합니다. Node 26과 저장소의 `.venv`를 사용해요. 배포 디렉터리는 매번 새 디렉터리로 만듭니다. 아래에서는 그 경로를 `$OUT`으로 적습니다.

1. **테스트**를 먼저 통과시킵니다. 명령은 [테스트](#테스트)에 있어요.
2. **화면 빌드**

   ```bash
   (cd frontend && npm ci && npm run build)
   ```

3. **조립**. 화면은 `frontend/dist`에서, 함수와 공용 모듈과 프로젝트 파일은 `deploy/vercel`에서 가져옵니다. `node_modules`, `.vercel`, `.env*`, `*.test.mjs`와 예전 폼 파일은 복사하지 않아요. 비어 있지 않은 디렉터리와 심볼릭 링크는 거절하고, 복사한 파일의 경로, 크기, SHA-256을 JSON으로 출력합니다.

   ```bash
   .venv/bin/python -B environment/assemble-public-app.py \
     --frontend-dist frontend/dist --vercel deploy/vercel --out "$OUT"
   ```

4. **게이트**. 조립한 디렉터리의 모든 파일을 읽어 루프백 주소, 로컬 포트 번호, DB 주소, Blob 토큰, 로컬 경로, 소스맵, 발행기의 비밀 패턴, 예상 밖 파일, 크기 초과(파일 4 MiB, 전체 8 MiB), `index.html`의 외부 주소와 인라인 스크립트 및 스타일을 찾습니다. `--secrets-from`으로 넘긴 비공개 파일의 값이 번들에 그대로 들어 있는지도 메모리에서만 대조해요. 출력에는 파일 경로와 규칙 이름만 나옵니다.

   ```bash
   .venv/bin/python -B environment/public-bundle-gate.py "$OUT" \
     --secrets-from ~/.config/riskgraph/vercel-worker.env ~/.config/riskgraph/neo4j-auth
   ```

   종료 코드 0만 통과입니다. 1은 발견 항목이 있다는 뜻이고, 2는 게이트가 실행되지 못했다는 뜻이에요(디렉터리 없음, 비공개 파일을 읽지 못함 등). 0이 아니면 배포하지 않습니다. 모델 키처럼 이 머신에 있는 다른 비공개 파일도 같은 인수에 경로로 추가하세요. 파일 내용을 명령줄이나 문서에 옮겨 적지 않습니다.

5. **Vercel CLI로 배포**. 이 머신에서는 Vercel CLI가 Windows 쪽에 로그인돼 있어 WSL에서 `cmd.exe`를 거쳐 실행합니다. 그래서 `$OUT`은 Windows에서 읽을 수 있는 위치여야 해요. 조립한 디렉터리에는 프로젝트 연결 정보(`.vercel/`)가 없으므로 게이트를 통과한 뒤 **기존** 프로젝트에 연결합니다. CLI가 표시하는 팀과 프로젝트 이름을 확인한 다음 진행하세요. 연결하면 토큰이 든 `.env.local`과 `.gitignore`가 함께 생깁니다. 올리기 전에 두 파일을 지우세요.

   ```bash
   cmd.exe /c "cd /d <Windows에서 본 배포 디렉터리> && vercel link --yes --scope theday --project riskgraph-live"
   cmd.exe /c "cd /d <Windows에서 본 배포 디렉터리> && vercel ls riskgraph-live --scope theday"
   cmd.exe /c "cd /d <Windows에서 본 배포 디렉터리> && vercel deploy --prod --skip-domain"
   ```

   `vercel ls`에서 현재 프로덕션 배포 주소를 적어 두세요. 되돌릴 때 필요합니다. `--skip-domain`은 프로덕션 빌드를 만들되 공개 주소에는 아직 연결하지 않아요. 연결한 뒤에 게이트를 다시 돌리면 `.vercel/project.json`이 예상 밖 파일로 잡히는데, 의도한 동작입니다. 게이트는 연결 전에 실행합니다.

6. **승격**. 새 배포 주소에서 화면과 `/api/v1/companies` 응답을 확인한 뒤 공개 주소에 연결합니다.

   ```bash
   cmd.exe /c "vercel promote <새 배포 주소> --scope theday"
   ```

7. **되돌리기**. 문제가 보이면 적어 둔 이전 배포로 되돌립니다.

   ```bash
   cmd.exe /c "vercel rollback <이전 배포 주소> --scope theday"
   ```

함수와 작업자가 같은 모듈을 쓰므로, 배포한 소스와 같은 커밋에서 [WSL 서비스를 다시 시작](#wsl-서비스)하세요. 승격 뒤에는 익명 브라우저에서 기업 탐색, 스크리너, 사례 라이브러리가 열리는지 봅니다. 질문 한 건을 제출하면 유료 호출이 발생하니 필요할 때만 하세요.

## WSL 서비스

**두 서비스는 2026-12-23에 멈추고 자동 시작을 껐습니다.** 저장소를 복구하기 전에는 아래 시작 명령을 실행하지 마세요. 작업자가 30초마다 저장소를 읽으므로 무료 한도를 넘길 수 있습니다. 이번 정지도 한도 초과 때문으로 추정하지만, 사용량 화면에서 확인하지는 않았습니다.

사용자 서비스 두 개가 공개 경로를 맡습니다. 서비스 파일은 체크아웃 위치를 `~/autorag-hackathon`으로 가정해요. Python 환경, 스냅숏, Neo4j, AutoRAG 준비는 [설치 가이드](../docs/development/stack-and-setup.md)를 따릅니다.

| 서비스 | 파일 | 역할 |
| --- | --- | --- |
| `riskgraph-public-api.service` | [wsl/riskgraph-public-api.service](wsl/riskgraph-public-api.service) | `riskgraph.workspace_api:app`을 uvicorn으로 `127.0.0.1:18081`에서 실행합니다. `/ready`, `/api/v1/...`, 예전 `/analyze`를 한 프로세스가 제공해요. `RISKGRAPH_WORKSPACE_DIST=/nonexistent`로 두어 이 프로세스는 화면 파일을 제공하지 않습니다. |
| `riskgraph-public-worker.service` | [wsl/riskgraph-public-worker.service.in](wsl/riskgraph-public-worker.service.in) | `deploy/wsl/worker.mjs`를 실행합니다. API 서비스가 있어야 시작해요. 아래의 두 환경 변수는 설정하지 않습니다. |

작업자는 Blob 접근 토큰 `BLOB_READ_WRITE_TOKEN`을 사용자 전용 환경 파일 `~/.config/riskgraph/vercel-worker.env`(권한 `600`)에서 읽습니다. 모델 키는 분석 서버의 로컬 설정에서 읽고, 작업자와 Vercel에는 두지 않아요. 작업자는 Python 변환 스크립트를 실행할 때 Blob 토큰을 환경에서 빼고 넘기며, 스크립트의 표준 오류는 버립니다. 환경 파일의 다른 변수는 그대로 전달되니 이 파일에는 Blob 토큰만 두세요. 함수와 작업자는 서로의 시계로 상태 시각, 오류 기록의 30초, 질문 만료 180초를 비교하므로 WSL 시계가 실제 시각과 크게 어긋나면 화면이 503으로 바뀌거나 질문이 바로 만료됩니다.

처음 등록할 때와 서비스 파일을 바꿨을 때:

```bash
npm ci --prefix deploy/vercel --ignore-scripts
mkdir -p ~/.config/systemd/user
install -m 600 deploy/wsl/riskgraph-public-api.service ~/.config/systemd/user/
sed "s|@NODE@|$(command -v node)|" deploy/wsl/riskgraph-public-worker.service.in > ~/.config/systemd/user/riskgraph-public-worker.service
systemctl --user daemon-reload
systemctl --user enable --now riskgraph-public-worker.service
```

코드나 스냅숏을 바꾼 뒤 다시 시작하고 상태를 확인할 때:

```bash
systemctl --user restart riskgraph-public-api.service riskgraph-public-worker.service
systemctl --user is-active riskgraph-public-api.service riskgraph-public-worker.service
curl --fail --silent --show-error http://127.0.0.1:18081/ready
journalctl --user -u riskgraph-public-worker.service -n 50 --no-pager
```

작업자는 시작하면서 상태를 올리고 읽기 모델을 미리 계산합니다. 그 전까지 공개 화면의 첫 조회는 202를 거쳐 조금 늦게 열릴 수 있어요.

## 로컬 시뮬레이터

Vercel과 Blob 없이 같은 경로를 이 머신에서 재현합니다. `deploy/dev`는 배포하지 않고, `deploy/vercel`이 가져오지도 않습니다.

```bash
node deploy/dev/serve.mjs --static "$OUT/public" --mailbox <빈 우편함 디렉터리> --port <포트>
RISKGRAPH_DEV_MAILBOX_DIR=<같은 우편함 디렉터리> RISKGRAPH_LOOPBACK_URL=<루프백 API 주소> node deploy/wsl/worker.mjs
```

첫 명령은 정적 파일을 `vercel.json`과 같은 헤더로 제공하고, 여섯 개의 v1 함수와 예전 분석 함수를 파일 우편함에 연결합니다. 시뮬레이터는 `127.0.0.1`로 들어오는 연결만 받고, 포트는 1024 이상이어야 해요. 두 번째 명령은 작업자를 같은 우편함에 붙입니다. 저장소 루트에서 실행하세요(작업자가 `.venv/bin/python`과 `src`를 상대 경로로 씁니다).

작업자의 환경 변수 두 개가 시뮬레이터와 운영을 가릅니다.

| 환경 변수 | 설정했을 때 | 설정하지 않았을 때(서비스) |
| --- | --- | --- |
| `RISKGRAPH_DEV_MAILBOX_DIR` | 그 디렉터리를 파일 우편함으로 씁니다. Blob 토큰을 환경에서 지우고, 사용량 장부는 메모리에만 둬요. 그래서 작업자를 다시 시작하면 하루 한도와 중복 실행 방지 기록이 사라집니다. | Blob 우편함과 `.scratch/public-worker/usage.sqlite` 장부 |
| `RISKGRAPH_LOOPBACK_URL` | 그 주소의 API를 씁니다. `http://127.0.0.1:<포트>` 또는 `http://localhost:<포트>`만 받고, 작업자와 두 Python 스크립트(`public_ask.py`, `public_result.py`)가 같은 값을 따릅니다. | `http://127.0.0.1:18081` |

시뮬레이터와 Vercel의 차이도 알아 두세요. 깨진 JSON 본문은 시뮬레이터가 함수 실행 전에 400으로 끊지만 Vercel에서는 함수가 422(질문) 또는 400(결과 조회)으로 답합니다. 파일 우편함은 만료(`ttlDays`)를 무시하니 끝나면 디렉터리를 지우세요. 시뮬레이터에서도 근거가 있는 질문을 제출하면 실제 모델 호출 비용이 듭니다.

## 테스트

```bash
node --test deploy/vercel/v1.test.mjs deploy/wsl/*.test.mjs
node deploy/vercel/request.test.mjs
PYTHONPATH=src:deploy/wsl .venv/bin/python -B -m pytest -q deploy/wsl
(cd frontend && npm test)
.venv/bin/python -B -m pytest -q tests/unit/test_public_release_tools.py
PYTHONPATH=src .venv/bin/python -B -m pytest -q tests/unit/test_workspace.py
```

순서대로 함수와 작업자(파일 우편함 포함), 예전 입력 검증, WSL 쪽 응답 변환, 화면, 조립과 게이트 스크립트, 워크스페이스 읽기 모델과 구간 경계를 검사합니다. 첫 명령은 `node:sqlite`를 쓰므로 저장소 기준인 Node 26으로 실행하세요. 함수의 `bucket`과 Python의 `bucket_day`는 같은 날짜 목록과 기대값으로 각각 검사합니다. 조립과 게이트 테스트는 임시 디렉터리만 써요. 함수 테스트는 `createHandlers({mailbox, now, uuid})`에 대역 우편함을 주입하도록 설계했습니다. 어느 테스트도 `POST /api/v1/ask`를 실제 서버에 보내지 않아야 합니다.

## 아직 실행으로 확인하지 않은 것

- 이 문서의 5, 6, 7단계를 새로 조립한 앱 디렉터리로 실행하지는 않았습니다. 2026-12-23에 이동 설정을 올리면서 `vercel link`, `--skip-domain` 배포와 승격이 작동하는 것은 확인했습니다. 되돌리기는 실행하지 않았습니다.
- 승격 전 배포 주소에서 함수가 Blob을 읽는지는 프로젝트의 환경 변수 범위와 배포 보호 설정에 달려 있습니다. 확인 전입니다.
- 게이트는 문자열과 파일 구성을 검사합니다. 브라우저에서 화면이 실제로 동작하는지는 시뮬레이터와 승격 전 확인으로 따로 봐야 해요.
- 게이트에 넘길 비공개 파일 목록은 위의 두 파일을 기준으로 적었습니다. 모델 키 파일의 위치는 이 문서에 적지 않았으니 운영자가 추가하세요.
