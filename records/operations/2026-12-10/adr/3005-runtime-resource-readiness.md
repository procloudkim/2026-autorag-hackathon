# 3005 리소스와 환경 수락

관련 작업은 READY-04, AUD-01다. 3000~3006의 최초 회고 기록은 2026-12-10T14:46:47+09:00 KST 인계에 연결했다. 각 행에 표기한 후속 결정 시각이 우선한다. 대안이 별도로 적히지 않은 항목은 검토 기록이 없다.

회고 기록. 패키지 확인, 실행 실측, 사용자 인계 및 보류 판단을 구분한다.

| 결정 | 상태 및 대표 범주 | 결정자, 시점과 권한 | 선택, 이유 및 영향 | 근거, 검증 및 후속 |
| --- | --- | --- | --- | --- |
| 3005.01 | 채택, 런타임/공급망 | 사용자, READY-04 지시 시점. submission은 증거 수락을 담당 | 공식 안정판 확인과 잠금, WSL 실제 실행, 두 DB 쿼리, Qwen 실호출 및 채택 Agent 구동 증거를 환경 READY 조건으로 둔다. 기존 환경은 읽기 전용으로 검증한다. | [구현 준비](../../docs/implementation-readiness.md), [TASKS](../TASKS.yaml). READY-02 및 READY-03의 설치, 버전, 잠금, 실행 증거를 검토한다. |
| 3005.02 | 보류, 런타임/공급망 | submission, 14:40 KST READY-04 점검 당시. 사용자 기준 적용 | DuckDB 2.0.1 SQL과 락 일치는 실측 통과로 기록하고 전체 READY는 보류한다. 당시 Neo4j 인증 Cypher와 Qwen 실제 요청은 확인되지 않았다. | [구현 준비](../../docs/implementation-readiness.md). 기존 세션 권한이 바뀌면 현재 실행 결과를 새 근거로 추가하여 재판정한다. |
| 3005.03 | 채택, 보안/권한 | 사용자, ENV-04 확장과 READY-04 지시 시점 | Qwen 모델, 호출 상태, 비용과 Codex 계정 사용량을 분리한다. 키 등록은 참가자 또는 권한 소유자가 직접 수행한다. 실행 메타데이터만 인계한다. | [리소스 로그](../RESOURCE_USAGE.jsonl), [HANDOFF](../HANDOFF.md). 확인된 금액, 호출 상태 및 시각만 적는다. |
| 3005.04 | 채택, 작업/검증 | submission, 2026-12-10T14:51:42+09:00 KST, 사용자 AUD-01 시정 권한 | 14:40 제한 셸의 UNKNOWN은 시점이 있는 관측으로 보존한다. 개발팀 소유 정본과 READY-03의 최신 증거에서 현행 판정을 읽고 제출관리 문서에는 수락 결과를 기록한다. | [개발 정본](../../../autorag-hackathon/docs/implementation-readiness.md), [READY-03](../../../autorag-hackathon/.scratch/control/ready-03-db.md), [운영 기록](../../docs/implementation-readiness.md). 이후 실측과 시각은 비교하고 이전 관측은 보존한다. |
| 3005.05 | 채택, 작업/검증 | submission, 2026-12-10T14:51:42+09:00 KST, 사용자 AUD-01 시정 권한 | 인증 Bolt 42를 개발 증거로 수락하고 Windows 독립 보고의 HTTP 202 및 401을 인증 스모크로 수락한다. 환경 스모크는 PASS, 개발 전체 환경은 정본의 PARTIAL, 제품 서비스와 영상 및 가산점은 HOLD로 관리한다. | [READY-03](../../../autorag-hackathon/.scratch/control/ready-03-db.md), [Release Gate](../RELEASE_GATE.md), [인계](../HANDOFF.md#ready-04-구현-준비-인계). HTTP 원시 로그와 제품 실행, Qwen 생성 API 호출 및 영상은 별도 증거가 들어오면 해당 범위만 갱신한다. |
