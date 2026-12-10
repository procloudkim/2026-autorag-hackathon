State: VERCEL_APP_LIVE_GRAPH_ETL_VERIFIED

# RiskGraph 작업 인계

## PUBLIC-01 공개 앱과 UX-AUDIT

사용자가 Vercel 공개 앱과 WSL 분석 서버를 확정했습니다. 담당은 RAG-오케입니다. 운영 URL, 원문 확인, 익명 질의 및 로컬 감사는 [실행 결과](public-01.md)와 [ADR 0008](../../docs/adr/0008-vercel-public-analysis.md)에 연결합니다.

## GRAPH-ETL 단일 명령 재검증

원문 파이프라인을 우선합니다. 16:07:49 KST 저장소 공개 상태 `PUBLIC`을 관측했고 추가 공개 및 영상 중지 지시에 따라 Windows 및 제출 담당에 인계했습니다. 16:08:13 KST 로컬 `riskgraph-release-publisher.service` 정지 후 `inactive/dead`를 확인했습니다. 기존 영상, 저장소 공개 설정, 운영 DB와 활성 포인터는 보존했습니다. 발행 재개는 이 작업의 후속 동작이 아닙니다.

발행기가 16:11:23 KST에 재시작된 것을 확인했습니다. 발행 로그에 16:13:34 PR 브랜치 `2a859b00` 푸시가 있습니다. 16:14:00 로컬 서비스를 재차 중지해 `inactive/dead` 확인, Windows에 인계했습니다. 원격 변경 취소나 비공개 전환은 실행하지 않았습니다.

데이터 담당은 단일 `rebuild --public-filings --fetch --as-of` 경로와 KIS 부정문 시정을 맡았고 총괄은 수기 manifest 없는 새 공간에서 3개 사례를 검증했습니다. 기준일 조회 4/4/4, 신라젠 공개 전일 0, 523노드/176관계, 재실행 증가 0. 확장 데이터에서 DART 원천 변형 시 최대주주 관계 1개만 소멸. 공식 원천 핀 불일치는 실패 JSON과 종료 1. [README](../../README.md), [새 실측](../../docs/evidence/isolated-graph-rebuild.json), [총괄 인계](dev-01.md).

## DEV-01 모델 인용 실측

16:05 KST 신라젠 화면 요청 `[private session reference omitted]`. 실제 OpenAI `gpt-6-luna` 200/verified, 행사 Qwen `qwen3.7-plus` 200/verified. 15:11 키 미등록은 등록 전 기준선이며 현재 결과는 정상 UI에서 두 서비스를 사용한 실행입니다. [질문 및 재현](../../README.md), [공식 원문과 호출 대조](../../docs/evidence/shillajen-model-citations.json).

## DEV-01 화면 통합

15:58 KST, 기업의 당시 이름 또는 DART 코드 선택, 분석 기준일, 공시 공개 시간선, 두 단계 그래프와 원문, 이전 질문을 포함하는 후속 질의를 운영 로컬 UI에 연결했습니다. 8501의 상태 응답과 8000의 `GET /ready`에서 준비 상태 및 3e82 스냅샷을 확인하고 DEV-04에 명령과 주소를 전달했습니다. 시장 가격은 미적재입니다. 영상 및 공개 보류는 별도 운영 경계입니다. [실행 지침](../../README.md)

## GRAPH-ETL 현재 인계

운영 스냅샷은 `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`입니다. 실제 정상 API와 Streamlit은 이 실행의 그래프와 원문을 반환합니다. DART 34건 중 영풍제지의 9건은 `00141404`로 모두 조회 후보가 됐습니다. 36개 문서 ID, 523노드와 176관계, 기준일 이후 검사용 9건과 교집합 0, 동일 입력 증가 0을 확인했습니다. 출력 폴더를 비워 시작한 공식 레시피도 통과했습니다. [총괄 재현 인계](dev-01.md), [문서별 및 API 결과](../../docs/graph-etl-results.md), [결정 0007](../../docs/adr/0007-product-integration-and-source-provenance.md). Git 조작은 발행 담당 소유입니다. 공개 및 제출 보류는 사용자가 관리합니다. Windows 담당이 다시 시작한 비공개 발행기에서 PR 검사와 병합 후 검사를 구분해 관측합니다. 15:48 private PR의 Git 트리에는 재취득 레시피 세 파일이 누락돼 checkout 회귀가 실패했습니다. 데이터 파일은 WSL에서 준비됐고 단일 발행 담당에게 정확한 허용 경로를 인계했습니다.

15:53 KST에 PR `3c97b563`의 레시피 세 파일과 해시 회귀 CI 통과를 확인했습니다. 같은 Git 트리를 빈 폴더에 복원한 실측은 34공시, 운영 스냅샷 일치, 523노드 및 176관계, 재실행 증가 0입니다. 광역 원문 검증을 시정한 뒤 실서비스 포함 로컬 전체 검사 108개와 하위 검사 15개 통과. [증거 및 이전 실패 기록](dev-01.md)

병합 커밋 `df8fb413`의 비공개 main CI도 성공했습니다. [병합 커밋 검사](https://github.com/procloudkim/2026-autorag-hackathon/actions/runs/48490965193)

## GRAPH-ETL 착수 당시 배정

사용자의 15:24 KST 전후 정정으로 추가 촬영, 최종 영상, 출시 및 공개를 보류합니다. WSL 단일 발행 서비스의 수동 중지 후 상태는 inactive/dead였습니다. 기존 영상, 정본, 그래프와 원문은 보존합니다. Windows의 원문 변형 실험에서 기존 3문서 7발췌의 11노드와 8관계는 DART 문구를 바꾼 뒤에도 8관계가 모두 같았고 DuckDB의 SHOW TABLES는 0개였습니다. 이를 과거 수기 경로로 분류합니다. 실제 판정은 독립 문서 수, 빈 DB 재구축, 관계별 출처, 같은 입력 재실행, 변형 사본과 제품 화면으로 합니다. 목표는 독립 원문 30~60건입니다.

| 담당 | 소유 작업 |
| --- | --- |
| RAG-codeer-2 | 원천 카탈로그, 원본 지문, 구조 파서, DuckDB staging과 격리 Neo4j 적재, CLI |
| RAG-coder | 생성 모델과 독립적인 ETL 전용 조회 포트와 분석 응답, 실패 시 판단 유보 |
| RAG-오케 | 원문만으로 CLI 독립 재현, 변형과 실패 대조, 실제 화면 및 인계 |
| 해커톤제출관리 | 기존 자료 보존, 영상과 출시 보류. Windows가 독립 감사 |

## DEV-01 제품 실행 당시 기록

2026-12-10 15:00 KST 개발 시작 지시를 수신했습니다. DEV-01은 FastAPI `POST /analyze`, Streamlit, README, 통합 E2E를 소유합니다. RAG-coder는 `src/riskgraph/application/analysis.py`의 `analyze(company, cutoff, question)`, RAG-codeer-2는 공개 근거와 그래프, 해커톤제출관리는 영상 및 재현 인계를 담당합니다. 기존 세 채팅에 라이브 인계를 보냈습니다. 개발 및 공유 가능한 과정 baseline을 확인한 뒤 소유 파일에 반영합니다. 15:30 통합, 15:45 안정화, 15:55 재현 인계 목표입니다. 설치와 감사는 병행하고 Windows는 실제 결과를 사후 대조합니다.

<a id="windows-smoke"></a>

## READY-01 Windows 독립 환경 스모크 수신

2026-12-10 14:46 KST 전후에 Windows 감사자가 AX-BASE에서 실행했고, 사용자가 결과를 전달했습니다. 아래 값은 그 보고에서 옮겼습니다. [0005.06](../../docs/adr/0005-orchestration-and-readiness.md)에 따라 [준비 체크리스트](../../docs/implementation-readiness.md)에 환경별 판정을 반영했습니다.

| 점검 경계 | 감사자가 관측한 값 | 판정 범위 |
| --- | --- | --- |
| FastAPI/Uvicorn 임시 루프백 | `GET /ready` → HTTP 200, JSON `{"ok":true}` | PASS. 임시 백엔드의 HTTP 응답 |
| Streamlit 임시 루프백 | `GET /_stcore/health` → HTTP 200, 본문 `ok` | PASS. Streamlit 헬스 응답 |
| Neo4j / DuckDB | 인증된 Bolt 읽기의 매개변수 `RETURN` → `42`. DuckDB 바인딩 SQL → `42` | PASS. 두 엔진의 읽기 및 바인딩. [READY-03의 14:52 재실행](ready-03-db.md)도 두 값과 일치합니다. |
| Neo4j 이미지 | 공식 Docker 다이제스트 `sha256:4a2fd4f41ce384aa7d6a74b399f22c202e154f3966119c28a18ed9a500904f5e` 확인 | PASS. 기존 이미지의 출처. 다른 인덱스를 가리키는 현재 태그의 배포는 보류입니다. [2001.07](../../docs/adr/2001-database-runtime-and-verification.md) |
| AutoRAG Lite | 상태 `state=success`, `stale=false`. 경고 `duplicate-scan-failed` | PASS. 해당 시점의 상태 응답. 중복 검사 성공 증거는 미확보입니다. |
| MinSync 런처 | `/state/work/.autorag/bin/minsync --version` → `0.7.9` | PASS. 실제 실행 경로와 버전. 최신 후보 채택과 전환은 READY-02 소관입니다. |

서비스 E2E는 PENDING입니다. 검색부터 생성과 인용까지의 실제 RiskGraph 요청은 개발 시작 후 검증합니다. Qwen 실호출은 키 등록에 의존합니다. 이 수신 기록은 READY-01의 증거 집계이며 GOV-01 전체에 대한 Windows 감사 종결 여부는 별도입니다.

## GOV-01 총괄 자체 확인 및 Windows 감사 인계

2026-12-10 KST. [공통 지침](../../docs/agents/decision-audit.md)을 먼저 발행하고 [루트 지침](../../AGENTS.md)에서 직접 읽도록 연결했습니다. 작업별 결정 ID, 실행 증거, 미결 항목과 담당은 [전체 체크리스트의 작업별 색인](../../docs/implementation-readiness.md#decision-index)에 있습니다. 총괄 본인의 작업은 ENV-01, PLAN-01, READY-01, GOV-01입니다.

| 작업 | 총괄 결정과 실제 근거 | 남은 조건 |
| --- | --- | --- |
| ENV-01 | [0002 제품](../../docs/adr/0002-product-and-sources.md), [0003 권한](../../docs/adr/0003-workspaces-and-authority.md), [0006 로컬 도구](../../docs/adr/0006-local-workflow.md), [원본 바이트 대조](context-applied.md) | RiskGraph 확정. 개발 시작은 사용자 지시 대기입니다. |
| PLAN-01 | [0005 배정 및 수락](../../docs/adr/0005-orchestration-and-readiness.md), [수신 브리프](riskgraph-cli-plan.md) | 비공개 링크의 본문이 도착하면 0002.06에 따라 실제 변경만 기록합니다. |
| READY-01 | [0004 기술 및 평가](../../docs/adr/0004-knowledge-and-engineering-principles.md), [스택 실측](ready-02-stack.md), [DB 스모크 및 TDD](ready-03-db.md) | 새 스택의 프로젝트 채택 증거와 Qwen 실호출은 별도 확인합니다. DB 기존 이미지 출처와 14:52 재실행 결과는 수신했습니다. |
| GOV-01 | [0001 감사](../../docs/adr/0001-decision-audit.md), [총괄 자체 확인](acks/orchestrator.json) | Windows가 독립 감사 결과를 남깁니다. 반려 시 해당 소유자가 결정과 증거를 연결해 시정하고 자기 ACK를 갱신합니다. |

재현은 개발 루트에서 `sha256sum docs/agents/decision-audit.md`와 `python3 -m json.tool .scratch/control/acks/orchestrator.json`으로 시작합니다. 발행 SHA-256은 `1a2fbd7704808c1b052f1a1264732b1a968b5bd6a0d7ff1b13281716adf744aa`입니다. [전체 색인](../../docs/implementation-readiness.md#decision-index)에서 각 작업의 담당 원본과 판정을 확인할 수 있습니다. 운영 인계와 제출 승인 상태는 [출력 루트](../../../autorag-hackathon-output/2026-12-10/HANDOFF.md)에서 확인합니다.

## READY-01 의존성 및 DB TDD 집계

14:50 KST에 사용자 확정 설치 증거, READY-02의 후보 검증 상태, READY-03의 DB TDD 결과를 [구현 준비 정본](../../docs/implementation-readiness.md)에 반영했습니다. 재현은 프로젝트 uv의 `sync --check --locked --offline` 및 `pip check --python .venv/bin/python`, `.venv/bin/python -B -m unittest discover -s db/scripts -v`, `db/scripts/smoke.py`의 두 엔진 점검, `environment/qwen-check --status`입니다. 새 조합은 READY-02 결과와 프로젝트 잠금 및 설치 버전이 일치할 때 채택 완료로 기록합니다.

## PLAN-01 수신 및 네 CLI 배정

2026-12-10 14:36 KST, RAG-오케가 Windows 감시자의 PLAN-01 배정을 수신하고 [RiskGraph CLI 계획 브리프](riskgraph-cli-plan.md)에 시작 시점, 완료 증빙, 부분 의존성과 사용자 승인 조건을 기록했습니다. 현재는 계획, 근거 조사, 환경 점검 단계입니다. 내부 접수 목표는 17:30 KST, 현장 마감은 17:40 KST입니다.

- PLAN-01 RAG-오케가 범위와 수락 조건을 관리합니다.
- PLAN-02 RAG-coder의 [14:36 환경 점검과 첫 E2E 계획](plan-02-runtime.md)을 수신했습니다. 호스트 실행 경로와 앱 실호출 검증은 후속 항목입니다.
- PLAN-03 RAG-codeer-2가 공개 원문과 사례별 기준일을 대조하고 골드 평가를 설계합니다.
- PLAN-04 해커톤제출관리가 출력 폴더에서 마감, 출처, 제출 증빙과 사람 승인을 관리합니다.

새 개인 대화 본문은 미수신입니다. 입수 시 PLAN-01에 수신 시각과 근거를 남기고 실제 변경만 해당 기존 티켓에 반영합니다. 다른 채팅의 수신이나 실행 완료는 담당자가 남긴 결과로 확인합니다.

## ENV-01 환경 구성 인계

**Product=RiskGraph.** 원본 PRD의 금융 사례, 기준일, 시연과 평가 지표를 유지합니다. ChangeLens는 공통 기술과 평가 기준의 참고 출처이며 1억 건은 MVP 필수 제약에서 해제됐습니다. 사용자 결정과 원문 대조 기록은 `.scratch/control/context-applied.md`에 있습니다.

## 네 WSL 역할과 후속 조건

| WSL 채팅 | 담당 범위와 인계 조건 |
| --- | --- |
| RAG-오케 | ENV-01의 사용자 결정, 작업 범위와 수락 조건을 기록하고 ENV-02와 ENV-03 결과를 해당 작업 ID로 검토합니다. |
| RAG-coder | ENV-02에서 개발 환경을 점검합니다. 준비 상태가 달라지면 해당 항목을 재검증해 `.scratch/control/result.md`에 기록합니다. |
| RAG-codeer-2 | ENV-03에서 Windows의 읽기 경로를 독립 점검하고 관측 가능한 범위를 `.scratch/control/env-observer.md`에 기록합니다. |
| 해커톤제출관리 | 네 번째 WSL 채팅입니다. `~/autorag-hackathon-output`에서 별도 출력과 제출 준비를 담당합니다. |

Windows Codex는 네 채팅의 진행과 산출물을 읽는 감시자입니다. 현재 권한과 기존 채팅으로 환경 구성만 진행합니다. 환경 점검이 끝나도 제품 개발은 사용자가 시작을 명시할 때까지 보류합니다. 실제 제출과 공개 업로드는 이번 인계 범위 밖입니다.

## ENV-02 환경 점검 | RAG-coder

- 범위는 AX-BASE의 Python 가상환경, Docker Compose, Neo4j, AutoRAG, Qwen과 임베딩 준비 상태입니다.
- 수락 조건은 구성 요소별로 설정, 실제 동작, 차단 사유를 구분하고 재현 명령을 남기는 것입니다. `.venv/bin/python --version`, `docker compose config -q`, `environment/qwen-check --status` 및 결과 문서의 명령으로 재현합니다.
- 담당자 결과는 `.scratch/control/result.md`의 `ENV-02`입니다. AutoRAG MCP 검색 1건을 확인했습니다. 점검 당시 Python 모듈 18개가 없었고 Docker 소켓 권한과 Qwen 키 문제로 Neo4j 인증과 Qwen 호출은 미검증입니다.

## ENV-03 감시 경로 점검 | RAG-codeer-2

- 범위는 Windows Codex가 AX-BASE의 네 WSL 채팅과 인계 상태를 기존 권한으로 읽는 경로입니다.
- 수락 조건은 Windows 경유 실행에서 네 역할의 마지막 턴 이벤트와 인계 상태 줄을 읽고 실행 결과와 관측 한계를 남기는 것입니다. WSL에서 `environment/session-status`, Windows에서 `wsl.exe -d AX-BASE -u k --exec ~/autorag-hackathon/environment/session-status`로 재현합니다.
- 담당자 결과는 `.scratch/control/env-observer.md`의 `ENV-03 사용자 확정 변경`에 있습니다. Windows 경유 실행은 종료 코드 0이었으며 네 채팅의 로그를 읽었습니다. 실시간 활동 상태는 미확인입니다.
