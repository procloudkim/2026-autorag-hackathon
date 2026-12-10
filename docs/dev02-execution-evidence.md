# 같은 실행으로 서비스 사용 증빙 연결

`POST /analyze` 응답의 `execution.id`를 화면, README, 영상 및 폼 초안의 연결 키로 사용합니다. 화면을 촬영한 요청에서 공개 증빙 JSON을 저장하고 그 실행 ID를 기록합니다. 별도 재현 실행에는 새 ID가 부여됩니다. JSON에서 다음 필드를 사용하며, 응답 전체를 복제할 필요는 없습니다.

| 경계 | 공개 증빙 | 해석 |
| --- | --- | --- |
| 실행 | `execution.id`, `execution.started_at`, `company`, `cutoff` | 시작 시각은 UTC입니다. 질문의 시점 기준일과 호출 시각은 별개입니다. |
| AutoRAG | `coverage.autorag.status`, `call.started_at`, `call.elapsed_ms`, `methods`, `retrieved_sources`, `stale` | 지연은 CLI 시도와 응답 해석을 포함한 앱 관측값입니다. 검색 seed에 포함된 공개 문서 ID, 근거 ID, 원문 URL과 위치만 기록합니다. 그래프 확장에서 추가된 인용은 카드에서 확인합니다. `minsync-bm25`로 실측한 실행은 모델 기반 생성이나 벡터 검색으로 표기하지 않습니다. |
| 행사 Qwen | `coverage.qwen.status`, `call.started_at`, `elapsed_ms`, `purpose`, `requested_model`, `response_model`, `http_status`, `verified_excerpt` | `call=null`이면 HTTP 호출 기록이 없습니다. 응답 모델 값이 없으면 요청에 사용한 모델 ID와 실제 응답 모델을 구분합니다. 확인된 인용문만 짧은 응답 예시로 사용합니다. 전송 및 검증 실패는 생성 성공으로 표시하지 않습니다. |
| CPU 임베딩 | `execution.cpu_embedding.status` | 현재 분석 요청의 상태는 `not_used`입니다. READY-02의 한국어 CPU 검증은 별도 실행이며 행사 Qwen HTTP 호출과 구분합니다. |

2026-12-10 15:14 KST 첫 실행 증빙에서 신라젠의 검색 방식은 `minsync-bm25`였으며 AutoRAG 출처 3건과 호출 지연 2,134ms를 관측했습니다. 같은 실행의 Qwen 상태는 `unverified_missing_key`이며 `call=null`이었습니다. 촬영 시에는 해당 화면에서 새로 실행한 ID로 증빙을 연결합니다. Qwen의 모델 및 공개 메타데이터 검증은 현재 HTTP 대역 테스트 결과입니다.

음성 자기소개는 텍스트 생성과 다른 모델 및 용도입니다. 공식 Model Studio 문서에는 `qwen3-tts-flash`와 `client.audio.tts.http`가 안내됩니다. 행사 접근 권한과 실제 음성 생성은 미확인입니다. 확인되고 실제 오디오가 제작된 경우에만 제출 담당이 음성 모델 ID와 사용 위치를 별도로 표시합니다. [공식 Qwen-TTS HTTP API](https://www.alibabacloud.com/help/en/model-studio/qwen-tts-api)

공개 증빙에는 키, 인증 헤더, 제공자 응답 ID, 팀 내부 엔드포인트와 계정 식별자를 넣지 않습니다. 폼 제출은 사용자가 직접 합니다.
