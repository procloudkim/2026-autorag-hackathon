# 공개 앱 운영

**이 앱은 2026-12-23에 중단했습니다.** 요청과 결과를 담던 비공개 Blob 저장소가 정지되어 질문 접수가 503 오류로 끝났습니다. 지금 `https://riskgraph-live.vercel.app/`으로 들어오면 [이동 설정](live-redirect/vercel.json)에 따라 [공시 이력 페이지](https://riskgraph-history.vercel.app/)가 열립니다. 질문 앱을 다시 열려면 저장소를 복구하고, 아래 절차대로 `deploy/vercel`을 배포한 뒤 WSL 서비스를 켭니다. 앱을 배포하면 이동 설정이 풀리고, 같은 주소에서 질문 앱이 다시 열립니다. [결정 기록](../docs/adr/4005-public-release.md)

아래는 앱을 운영할 때의 구성과 절차입니다. Vercel 프로젝트 `theday/riskgraph-live`가 질문을 받습니다. **웹 페이지와 분석 서버는 따로 운영합니다.** Vercel 배포가 성공해도 답변을 받으려면 WSL 작업자와 분석 API, Docker의 데이터 서비스가 실행 중이어야 해요.

| 구성 | 위치 | 역할 |
| --- | --- | --- |
| 공개 웹과 함수 | [Vercel 소스](vercel/) | 기업, 기준일, 질문을 검사해 비공개 Blob에 넣고, 브라우저에 결과 조회용 임의 ID를 돌려줍니다. |
| WSL 작업자 | [worker.mjs](wsl/worker.mjs) | 대기 중인 요청을 한 건씩 꺼내 같은 호스트의 분석 API에 전달합니다. |
| 분석 API와 응답 검증 | [public_result.py](wsl/public_result.py) | `127.0.0.1:18081/analyze`를 호출합니다. 적재 기록과 인용 출처를 대조한 뒤 브라우저에 필요한 필드만 반환해요. |
| 로컬 리서치 워크스페이스 | [워크스페이스 안내](../docs/workspace.md) | 사례 라이브러리, 스크리너와 공시 시간선을 제공합니다. WSL의 8600번 포트에서 실행합니다. |

## WSL 분석 서버 준비

아래 명령은 WSL 저장소 루트에서 실행합니다. 서비스 파일은 체크아웃 위치를 `~/autorag-hackathon`으로 가정해요. 먼저 [설치 가이드](../docs/development/stack-and-setup.md)에 따라 Python 환경, 공시 스냅샷, Neo4j와 AutoRAG를 준비하세요. 작업자는 내장 SQLite를 지원하는 Node 26에서 검증했습니다.

1. `npm ci --prefix deploy/vercel --ignore-scripts`로 잠금 파일의 의존성을 설치합니다.
2. 기존 Vercel 프로젝트에 연결된 비공개 Blob의 `BLOB_READ_WRITE_TOKEN`을 WSL 사용자 전용 환경 파일 `~/.config/riskgraph/vercel-worker.env`에 설정합니다. 파일 권한은 `600`입니다. 모델 키는 분석 서버의 로컬 설정에서 읽어요.
3. 사용자 서비스 두 개를 등록하고 준비 상태를 확인합니다.

```bash
mkdir -p ~/.config/systemd/user
install -m 600 deploy/wsl/riskgraph-public-api.service ~/.config/systemd/user/
sed "s|@NODE@|$(command -v node)|" deploy/wsl/riskgraph-public-worker.service.in > ~/.config/systemd/user/riskgraph-public-worker.service
systemctl --user daemon-reload
systemctl --user enable --now riskgraph-public-worker.service
systemctl --user is-active riskgraph-public-api.service riskgraph-public-worker.service
curl --fail --silent --show-error http://127.0.0.1:18081/ready
```

## 웹 배포와 실제 요청 확인

먼저 저장소 루트에서 입력 검증과 공개 응답의 인용 계약을 검사합니다.

```bash
node deploy/vercel/request.test.mjs
PYTHONPATH=src:deploy/wsl .venv/bin/python -m pytest -q deploy/wsl/test_public_result.py
```

Vercel CLI로 `deploy/vercel` 디렉터리를 **기존** `theday/riskgraph-live` 프로젝트에 연결합니다. CLI에 표시된 팀과 프로젝트를 확인한 뒤, 같은 디렉터리에서 `vercel deploy --prod`를 실행하세요. GitHub Actions는 소스 및 DB 테스트와 배포 파일 검사를 맡고, 이 Vercel 프로덕션 배포는 CLI에서 수행합니다.

배포 후 익명 브라우저에서 기업, 기준일과 질문을 선택해 한 건 제출하세요. 접수 응답은 HTTP 202입니다. 처리가 끝나면 결과 조회가 HTTP 200을 반환하고, 화면에 근거 또는 판단 유보 사유가 표시돼요. 근거가 있다면 공식 원문을 열고 실제 문서와 인용문을 대조합니다.

## 대기와 장애를 확인하는 기준

- **접수 간격**은 20초 단위입니다. 같은 슬롯에 다른 요청이 접수되면 HTTP 429와 재시도 간격을 반환해요. WSL 작업자는 유휴 시 30초 간격으로 대기를 확인합니다.
- **분석 한도**는 UTC 하루 최대 80건입니다. 작업자가 처리할 때 접수 후 3분을 넘긴 요청에는 만료 안내를 반환해요. 화면만 열리고 결과가 오지 않으면 WSL 두 서비스와 위 준비 상태 주소부터 점검하세요.
- **보관 범위**는 요청과 결과입니다. 처리가 끝나면 대기 중이던 입력을 지웁니다. 비공개 Blob에는 업로드 시 1일 만료를 설정해요. 로컬 중복 실행 기록은 요청 ID와 UTC 날짜를 보관합니다. [요청 저장 코드](vercel/lib/mailbox.mjs) | [Vercel Blob 만료 기준](https://vercel.com/changelog/vercel-blob-now-supports-ttls-for-automatic-deletion)
