# Release Gate

**제출 상태: 준비 중.** 사용자가 이메일 기록 동의와 실제 폼 전송을 직접 수행한다. 사용자가 접수를 확인할 때까지 제출 완료로 전환하지 않는다. 기술 게이트의 HOLD는 아래 항목에 별도로 표시한다.

| 검증 항목 | 상태 |
| --- | --- |
| 행사 당일 신규 Git 저장소 | UNKNOWN |
| 13:00 이후 개발 커밋 이력 및 주최 측 개발 시작 준수 | UNKNOWN |
| 핵심 서비스 정상 실행 | PARTIAL, 정본 ETL 영풍제지 제품 화면 및 원문, 검증된 인용 확인. 공개 제출 SHA 대조 대기 |
| Qwen API 실제 호출 성공 | PASS, 로컬 제품 런타임 범위. 촬영 실행과 같은 영수증에서 qwen3.7-plus, HTTP 200, 14,157ms, verified |
| AutoRAG Agent 실제 호출 성공 | PASS, 로컬 제품 런타임 범위. 같은 실행의 minsync-bm25, 3,221ms, 원문 근거 8개와 생성 인용 연결 |
| 영상에 두 API 실제 호출 증빙 포함 | 00:47.8~01:02.2에 AutoRAG와 두 모델의 같은 요청 기록이 이어지고 01:02.2~01:12.6에 인용과 원문이 표시됩니다. [공개 영상](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c) |
| README에 모델과 용도 명시 | 제품 `qwen3.7-plus`, `gpt-6-luna` 및 AutoRAG 검색 위치를 공개 [README](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/README.md)와 대조했습니다. |
| 문제 정의 및 대상 사용자 명시 | PARTIAL, 로컬 PRD 섹션 확인 |
| 기술 아키텍처 및 실행 방법 명시 | UNKNOWN |
| 공식 제출 폼 필수 항목 확인 | PARTIAL, 필수 답안 6문항과 이메일 기록 체크 1개 확인. 최종 접수 시 본인 계정 이메일 기록 동의 확인 및 입력값 대기 |
| Secret 및 API Key 노출 검사 | PARTIAL, 확정본 타임코드별 표본 프레임 및 대본, 자막, 영수증의 키와 개인 경로 패턴 확인. 공개 빌드 자산 별도 확인 대기 |
| 제출 링크 접근 및 접수 완료 확인 | 익명 페이지와 MP4 응답 HTTP 200, 바이트 범위 요청 HTTP 206을 확인했습니다. 공개 MP4는 19,477,268바이트이고 로컬 QA 파일과 SHA-256 `a406e17f8f6caadc7a13cedd096f9ae009f7a0bfb2d5881fb3f43baf477d0dc1`가 일치합니다. 새 Windows Edge 프로필에서 기본 음량에서 가청 오디오 신호와 영상의 마지막 프레임까지 확인했어요. 공식 폼은 사용자가 제출합니다. [복사용 답안](FORM_DRAFT.md) |

1차 심사 시연 영상의 제작 및 제출은 필수다. 영상은 3분 이하이며 비로그인 상태에서 재생돼야 한다. 결선 발표자료는 선택 사항으로 처리한다.

공개된 최종본은 인물 연출, 실제 제품 화면과 DART를 연결한 「하루 차이」입니다. 최종 영상 154.4초, 19,477,268바이트, SHA-256 `a406e17f8f6caadc7a13cedd096f9ae009f7a0bfb2d5881fb3f43baf477d0dc1`입니다. [공개 플레이어](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c), [GitHub Pages에 공급한 코드](https://github.com/procloudkim/2026-autorag-hackathon/commit/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb)

## READY-04 구현 환경 게이트

[구현 준비 체크리스트](../docs/implementation-readiness.md)의 공식 배포 및 최신 호환 안정판 확인, 버전과 이미지 잠금, WSL 설치와 구동, 실제 DuckDB SQL 및 Neo4j Cypher, 행사 Qwen 실호출, 채택한 AutoRAG Agent 런타임 증빙을 모두 수락한 뒤 환경을 READY로 표시한다. READY-02 및 READY-03 인계에는 재현 명령, WSL 실행 맥락, 시각, 버전 및 민감정보 없는 결과가 필요하다.

AUD-01에서 DB 환경 스모크를 **PASS**로 수락했다. DuckDB와 인증 Bolt 결과는 각각 42이며, Windows 독립 테스트가 정상 인증 HTTP 202와 미인증 401을 보고했다. 전체 환경은 개발 정본의 **PARTIAL** 판정을 참조한다. [개발 구현 준비 정본](../../autorag-hackathon/docs/implementation-readiness.md), [READY-03 DB 실측](../../autorag-hackathon/.scratch/control/ready-03-db.md)

정본 ETL을 사용하는 제품의 런타임 및 공개 영상 증거를 연결했다. 신규 제작과 추가 배포는 보류를 유지한다. 심사 점수는 주최 측이 판정한다.

## GOV-01 외부 실행 사전 감사

DEV-04 지시에 따라 제품 개발의 착수와 진행은 감사, ADR 및 ACK 전제 없이 진행한다. 결과가 나오면 결정별 ADR, 소유자 ACK, 실제 증거를 대조해 결함만 소유자에게 돌려보낸다. 사용자가 직접 제출하기 전 필수 자료의 검증 결과를 인계한다. 보류와 예외도 ID로 확인한다. Windows 감사에서 발견한 누락, 중복 또는 불일치는 소유자 보완과 재검증을 기다린다.

| 감사 대상 | 판정 기준 | 14:46:47 KST 검토 |
| --- | --- | --- |
| 결정 기록 | 검토 시점까지의 실질 결정과 변경, 보류, 예외에 ID와 후속이 있음 | 제출관리 ADR 3000~3006 연결. 개발팀 결정과 ACK는 소유자 인계 및 독립 감사 대상 |
| 작업자 확인 | 저장된 정본을 직접 읽은 해시와 소유 결과물의 근거가 일치 | 정본 확인과 submission ACK 상태는 HANDOFF 참조 |
| 외부 승인 | 대상, 실행 행위, 승인권자, 승인 시각의 증거가 각 행위와 일치 | 증거 미확보, 외부 공개 및 제출 HOLD |
| 객관적 결과 | 승인 후 실제 실행과 결과가 인계에 연결됨 | 공개 상태와 접수 증거 미확보. 마감 또는 접수 확인 조건은 ADR 3003 참조 |

## ETL 선행 조건 충족과 로컬 제작

기존 영상 및 QA 기록을 보존했다. 수동 매니페스트의 독립 재현 실패와 정본 `3e82bb99f9cb`의 시정 실측, 빈 체크아웃 격리 재구축 명령 및 영수증을 [제출 증거표](SUBMISSION_CHECKLIST.md#3-데이터-및-etl-제출-증거표)에 연결했다. 이미 공개된 175초 영상의 인증 없는 접근과 실제 파일을 대조했다. 공식 폼의 이메일 동의, 전송, 접수는 사용자 전담이다.
