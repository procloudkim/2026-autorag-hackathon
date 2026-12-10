State: VERIFIED

# ENV-03 Windows 세션 감시 확인

AX-BASE의 Codex CLI 버전은 `codex --version`으로 확인한 `0.175.0`입니다. `sessions.json`의 기존 두 ID를 보존하고 `RAG-codeer-2`를 추가했습니다. 등록 파일 권한은 `600`, 스크립트 권한은 `755`입니다.

## 실제 점검 명령

```bash
environment/session-status
stat -c '%a %n' .scratch/control/sessions.json environment/session-status
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/environment/session-status
```

WSL에서 직접 실행했을 때 세 로그를 모두 읽었습니다. Windows 실행 파일을 샌드박스 안에서 호출한 첫 시도는 WSL vsock 오류로 종료 코드 1을 반환했습니다. 승인된 동일 명령으로 다시 실행했을 때 Windows의 `wsl.exe`를 통해 AX-BASE의 세 로그와 인계 상태 줄을 읽었고 종료 코드는 0이었습니다.

| 채팅 | 세션 ID | Windows 경유 실행에서 마지막으로 읽은 턴 이벤트 | 실시간 상태 |
| --- | --- | --- | --- |
| RAG-오케 | `[private session reference omitted]` | `task_started` (2026-12-10T05:16:59.514Z) | `unknown` |
| RAG-coder | `[private session reference omitted]` | `task_complete` (2026-12-10T05:17:43.549Z) | `unknown` |
| RAG-codeer-2 | `[private session reference omitted]` | `task_started` (2026-12-10T05:16:59.714Z) | `unknown` |

Windows 경유 실행 시점에 읽은 인계 상태는 `task.md`의 `ENVIRONMENT_SETUP`과 `result.md`의 `ENVIRONMENT_CHECKED_WITH_BLOCKERS`였습니다.

## 관측 한계

스크립트는 로컬 JSONL에서 읽은 마지막 턴 이벤트와 시각을 표시합니다. Codex v0.175의 버퍼링으로 최신 이벤트가 파일에 아직 기록되지 않았을 수 있고, 페이지 단위로 제공되는 이력도 일부만 보일 수 있습니다. 로그 읽기 성공은 실시간 진행 여부를 확인한 것과 별개이므로 모든 세션의 실시간 상태를 `unknown`으로 표시합니다. 점검 범위는 Windows에서 WSL을 경유하는 명령 실행과 파일 읽기입니다.

## ENV-03 보완 점검

[Codex 앱 서버 공식 문서](https://learn.chatgpt.com/docs/app-server)에서 Unix 소켓의 WebSocket 전송과 `thread/read` 및 `thread.status` 형식을 확인했습니다. 기존 설치의 `codex app-server proxy --help`로 로컬 제어 소켓용 프록시를 확인했습니다. 샌드박스 안에서 `codex app-server proxy </dev/null`을 실행했을 때 소켓 연결은 `Operation not permitted`를 반환했습니다.

```bash
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec /usr/bin/python3 /tmp/env03-thread-read.py
```

임시 점검 스크립트는 초기화에 성공하면 등록된 세 ID에 `thread/read`를 `includeTurns=false`로 호출하도록 구성했습니다. 첫 실행에서는 WSL 비로그인 환경의 PATH에서 Codex를 찾지 못했습니다. 설치된 Codex의 절대 경로를 사용한 승인 실행에서는 상태 응답 없이 4초 제한에 도달했습니다. 점검한 Python 환경과 Node 모듈 경로에서는 Unix WebSocket에 바로 사용할 기존 라이브러리도 확인되지 않았습니다.

감시 스크립트는 기존 JSONL 읽기를 그대로 사용합니다. 세 채팅의 실시간 활동 및 승인 대기는 이번 연결 점검으로 확인되지 않았습니다.

## ENV-03 사용자 확정 변경

제품은 RiskGraph입니다. ChangeLens는 공통 기술과 평가 기준을 참조하는 데만 사용합니다. 기존 세 세션 매핑을 보존하고 작업 폴더가 `~/autorag-hackathon-output`인 `해커톤제출관리`를 세션 ID `[private session reference omitted]`로 추가했습니다. 감시 스크립트는 세션 ID로 공용 Codex 로그를 찾으므로 등록 파일은 기존 이름과 ID 형식을 유지합니다.

```bash
/mnt/c/Windows/system32/wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/environment/session-status
sed -n '1,80p' "$HOME/autorag-hackathon-output/.scratch/submission/status.md"
```

Windows 경유 감시 명령은 종료 코드 0을 반환했습니다. `RAG-오케`, `RAG-coder`, `RAG-codeer-2`, `해커톤제출관리` 모두 `local log read`로 표시됐습니다. 제출관리 로그의 마지막 턴 이벤트는 `task_complete` (2026-12-10T05:21:44.841Z)였으며, 네 채팅 모두 실시간 상태는 `unknown`으로 표시됐습니다. 이 이벤트로 제출 완료 여부를 판단할 수 없습니다.

제출 상태 문서를 읽었습니다. 전체 상태는 대기이며 공개 저장소 링크, 프로젝트 설명, 시연 영상, 제출 접수 증빙은 모두 미수신으로 기록돼 있습니다.

## GOV-01 결정 기록

결정 `2002.01`~`2002.03`의 선택, 근거와 후속은 [ADR 2002](../../docs/adr/2002-wsl-observer-evidence.md)에 기록했습니다.
