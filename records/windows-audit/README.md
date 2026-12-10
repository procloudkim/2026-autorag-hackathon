# Windows 의사결정 감사

Windows PowerShell에서 이 폴더를 작업 위치로 열어 실행합니다. 표준 Python 3.10 이상을 사용하며, 이 PC에서 검증한 명령은 다음과 같아요.

```powershell
py -3.12 -B -X utf8 audit.py --once
py -3.12 -B -X utf8 audit.py --watch --interval 30
py -3.12 -B -X utf8 -m unittest -v test_audit
```

`--watch`는 30초 간격으로 두 WSL 정본을 읽습니다. Windows OS 파일 잠금이 두 감시 프로세스의 동시 실행을 방지해요. `--once`는 이미 진행 중인 감시와 함께 사용할 수 있습니다. 종료 코드는 0이면 문서 검증 성공, 3이면 문서 증거 불충분, 2이면 실행 오류, 5이면 해당 잠금이 이미 사용 중임을 뜻합니다.

## 읽는 범위

- 소스 정본은 `\\wsl.localhost\AX-BASE\home\k\autorag-hackathon`, 제출 정본은 `\\wsl.localhost\AX-BASE\home\k\autorag-hackathon-output`입니다.
- 공통 지침, 두 ADR 폴더, 역할별 ACK, 지정된 인계 파일, 소스의 `src`, `source`, `app`, `db`, `config`, `tests` 및 운영 정본을 검사합니다. Git 전체 이력이나 WSL 대화 기록은 조회하지 않아요. 접수 표식이 생겼을 때 기존 ENV-04 상태표 한 개도 확인합니다.
- 승인 확인서의 각 명시적 증거 경로는 `src:` 또는 `ops:`로 시작하고, 해당 루트 내부 파일이어야 합니다. 상대 경로 역참조, 기기 이름, 링크와 민감한 경로를 거부합니다. 추가로 인용한 일반 파일은 존재 여부만 읽어요. 본문, 자격증명과 세션 대화는 결과에 내보내지 않습니다.

## 결과 해석

`state/latest.json`에 각 역할의 ACK 상태, 최신 지침 SHA-256, ADR 번호·소유 범위, 증거 파일 수, 변경 매핑, 접수 상태가 나옵니다. 현재 지침 해시, 유효한 KST 작성 시각, 활동 ID, 해당 담당 범위 ADR, 자기 역할에 대한 문장, 실제 근거 파일을 검사해요. `ACK_DOCUMENTS_VERIFIED`는 이 형식을 확인했다는 뜻입니다. `human_comprehension`과 `technical_execution`은 독립적으로 확인할 때까지 `NOT_VERIFIED`입니다.

`state/baseline.json`은 **최초 정상 접근 시각**의 파일 지문입니다. 그 이전에 만들어진 작업의 변경 이력은 복원할 수 없어요. 이후 추가, 수정, 삭제를 누적 비교해 ACK에서 직접 언급한 파일과 미분류 변경을 나눕니다. 인용 역할은 작성자에 대한 증명이 아닙니다. `STATUS.json`은 마감 카운트다운과 단순 시각을 제외하고 상태에 의미가 있는 다섯 필드만 비교해요. 단일 파일은 최대 2 MiB까지 검사하며 초과는 누락으로 기록합니다.

`state/events.jsonl`은 결과나 파일 지문이 변경될 때만 추가됩니다. `state/watch.json`은 최근 감시 프로세스 PID와 시작 시각으로, 현재 프로세스 생존 여부는 Windows에서 `Get-Process -Id <PID>`로 확인해요. 일정 간격의 파일 확인 방식이므로 두 검사 사이에 변경 후 원복된 내용은 남지 않을 수 있습니다.

## 종료

2026-12-10 17:40 한국시각에 감시를 끝냅니다. 그 전에 기존 `logs/submission.verified`가 생성되고, 제출 체크리스트와 기존 ENV-04 상태표의 접수 확인 행에 실제 KST 시각과 접수 증빙 참조가 함께 있으면 일찍 종료해요. 출력되는 `RECORDED_HUMAN_CONFIRMATION`은 운영자가 남긴 접수 확인 기록을 뜻합니다. 폼 계정이나 원격 제출 시스템에 접근하지 않습니다. 형식이 다른 접수 근거는 `MARKER_EVIDENCE_UNVERIFIED`로 두고 수동으로 확인합니다.

## 추가된 관측 범위

구현 준비 문서, 도메인 지침, `uv.lock`, `.gitignore`, `.python-version`, `.codex/config.toml`, 환경 구축 도구 4개와 PRD가 정의한 루트 문서 5개도 명시적으로 확인합니다. 전체 목록은 `audit.py`의 `SCOPE_V2`에 있습니다. `uv.lock`은 파일 전체를 메모리에 올리지 않고 지문만 계산해요. `state/scope-v2.json`과 `latest.json`의 `scope_v2_first_observed`에서 기존 감시 범위 밖에 있었던 파일의 최초 관측을 확인할 수 있습니다. 기준선은 보존하며 감시기 변경 근거는 `ADR.md`에 남겨요.

출력 루트의 AGENTS.md와 docs/implementation-readiness.md, 날짜 폴더의 운영 정본 및 ADR/ACK가 대상입니다. 기존 baseline.json과 events.jsonl은 제자리에 보존하고, 비교 시점에만 예전 운영 키를 날짜 포함 경로로 변환해요. 최초 추가 관측은 state/scope-v3.json에 기록합니다.
