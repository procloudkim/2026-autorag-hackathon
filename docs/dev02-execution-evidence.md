# 같은 실행으로 서비스 사용 증빙 연결

`POST /analyze` 응답의 `execution.id`를 화면, README, 영상 및 폼 초안의 연결 키로 사용합니다. 화면을 촬영한 요청에서 공개 증빙 JSON을 저장하고 그 실행 ID를 기록합니다. 별도 재현 실행에는 새 ID가 부여됩니다. JSON에서 다음 필드를 사용하며, 응답 전체를 복제할 필요는 없습니다.

| 경계 | 공개 증빙 | 해석 |
| --- | --- | --- |
| 실행 | `execution.id`, `execution.started_at`, `company`, `cutoff` | 시작 시각은 UTC입니다. 질문의 시점 기준일과 호출 시각은 별개입니다. |
| AutoRAG | `coverage.autorag.status`, `call.started_at`, `call.elapsed_ms`, `methods`, `retrieved_sources`, `stale` | 지연은 CLI 시도와 응답 해석을 포함한 앱 관측값입니다. 검색 seed에 포함된 공개 문서 ID, 근거 ID, 원문 URL과 위치만 기록합니다. 그래프 확장에서 추가된 인용은 카드에서 확인합니다. `minsync-bm25`로 실측한 실행은 모델 기반 생성이나 벡터 검색으로 표기하지 않습니다. |
| 행사 Qwen | `coverage.qwen.status`, `call.started_at`, `elapsed_ms`, `purpose`, `requested_model`, `response_model`, `http_status`, `verified_excerpt` | `call=null`이면 HTTP 호출 기록이 없습니다. 응답 모델 값이 없으면 요청에 사용한 모델 ID와 실제 응답 모델을 구분합니다. 확인된 인용문만 짧은 응답 예시로 사용합니다. 전송 및 검증 실패는 생성 성공으로 표시하지 않습니다. |
| CPU 임베딩 | `execution.cpu_embedding.status` | 현재 분석 요청의 상태는 `not_used`입니다. READY-02의 한국어 CPU 검증은 별도 실행이며 행사 Qwen HTTP 호출과 구분합니다. |

2026-12-10 15:21 KST, Streamlit AppTest가 실제 분석 API에 제출한 신라젠 실행에서 화면의 실행 ID와 공개 JSON의 ID가 `bfcf5cf8-212e-49c4-9334-28aed44484e5`로 일치했습니다. 같은 실행의 AutoRAG는 `minsync-bm25`, 출처 3건, UTC `06:21:53.697Z`, 1,899ms였습니다. Qwen 요청 모델과 응답 모델은 모두 `qwen3.7-plus`였고 HTTP 200, UTC `06:21:56.141Z`, 21,387ms였습니다. 검증된 응답 인용의 근거 ID는 `SL-KIND-20190319002301-20C`입니다. 촬영에서 새 요청을 제출한 경우 그 화면의 새 ID와 해당 JSON으로 증빙을 연결합니다.

키 등록 전 Qwen은 `unverified_missing_key`였고, 등록 이후에도 HTTP 200 뒤 인용 검증이 실패한 요청은 `unverified_output`으로 기록했습니다. Qwen 하위 프로세스의 35초 전체 제한에 도달하면 `unverified_worker_timeout`을 반환합니다. HTTP 메타데이터를 수집하지 못한 경우 `call=null`이며, 검색 근거와 경로는 표시됩니다.

음성 자기소개는 별도 모델과 용도입니다. 제출 담당은 행사 계정에서 `qwen3-tts-flash`와 Serena 음성으로 한국어 WAV 생성 및 디코딩을 확인했다고 보고했습니다. 최종 영상의 사용 여부와 타임코드는 제출 담당의 제작 기록에서 확인합니다. [공식 Qwen-TTS HTTP API](https://www.alibabacloud.com/help/en/model-studio/qwen-tts-api)

공개 증빙에는 키, 인증 헤더, 제공자 응답 ID, 팀 내부 엔드포인트와 계정 식별자를 넣지 않습니다. 폼 제출은 사용자가 직접 합니다.
