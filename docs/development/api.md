# RiskGraph HTTP API

WSL에서 FastAPI는 기본 `http://127.0.0.1:8000`, Streamlit은 `http://127.0.0.1:8501`에서 실행합니다. 화면은 기업, 기준일, 질문을 API로 보냅니다. 다른 클라이언트도 같은 계약을 사용해요. 대화형 명세는 기동한 API의 `/docs`, 기계 판독용 명세는 `/openapi.json`에서 열 수 있습니다. [설치와 기동](stack-and-setup.md), [라우트와 입력 모델](../../src/riskgraph/api.py)

## 활성 스냅샷 확인

```bash
curl -sS -i http://127.0.0.1:8000/ready
```

`GET /ready`는 활성 스냅샷의 창고와 원문을 읽어 확인합니다. 성공 시 HTTP 200과 `status`, `namespace`, `run_id`, `document_count`, `capture_count`를 반환해요. 2026-12-10에 확인한 응답은 `dev03-etl-v1`, 문서 36건, 원천 캡처 88건이었습니다. 읽기 실패는 HTTP 503과 `detail`로 표시합니다. 검색, 그래프 질의, 모델 인증 여부는 실제 분석의 `coverage`에서 개별 확인하세요. [준비 검사 구현](../../src/riskgraph/adapters/analysis_runtime.py)

## 분석 요청

`POST /analyze`에 `Content-Type: application/json`으로 다음 세 필드를 보냅니다. 모든 값은 문자열이며 서버가 양 끝 공백을 제거해요. 필드가 빠지거나 정의되지 않은 필드가 있으면 HTTP 422입니다.

| 필드 | 형식 | 의미와 예시 |
| --- | --- | --- |
| `company` | 1~100자 | 공시에서 식별한 기업명. 예제는 `신라젠`을 사용합니다. |
| `cutoff` | `YYYY-MM-DD`, 실제 달력 날짜 | 이 날짜에 공개된 자료까지 포함해요. `2023-02-30`은 422입니다. |
| `question` | 1~2,000자 | 모델과 검색에 전달할 실제 질문. 공백으로만 된 값은 422입니다. |

아래 명령은 시연 스냅샷에서 공시가 나오기 전 날짜를 조회해요. 로컬에서 HTTP 200, 적격 근거 0건, 모델 호출 0회를 확인했습니다.

```bash
curl -sS -i http://127.0.0.1:8000/analyze \
  -H 'Content-Type: application/json' \
  --data '{"company":"신라젠","cutoff":"2019-03-18","question":"공시의 상환 조건은 무엇인가요?"}'
```

같은 스냅샷에서 답변까지 확인할 때는 `cutoff`를 `2019-03-21`로 바꾸고 질문에 “증권 발행결과 공시의 제30회 전환사채 실제발행금액과 납입일은 무엇인가요?”를 넣으세요. 이 요청은 로컬의 검색, Neo4j와 설정된 모델 서비스를 사용하며 사용량이 발생할 수 있습니다. 기존 실행의 모델, 선택된 원문과 화면 표시를 영수증에서도 확인할 수 있어요. [2019-03-21 실행 영수증](../evidence/shillajen-model-citations.json)

## 응답을 읽는 순서

| 최상위 필드 | 클라이언트가 확인할 내용 |
| --- | --- |
| `company`, `cutoff` | 어떤 기업과 시점에 대한 결과인지 확인해요. |
| `execution` | `id`, UTC `started_at`과 해당 요청의 `cpu_embedding` 사용 상태입니다. |
| `coverage` | `etl`, `evidence`, `autorag`, `graph`, `openai`, `qwen` 각각의 `status`를 읽습니다. 수행 단계에 따라 카운트, 조회한 출처, 경로, 모델 호출 기록이 추가돼요. 모델 호출 기록에는 응답 시간, HTTP 상태와 함께 모델 회사가 알려 준 토큰 수(`input_tokens`, `output_tokens`)가 있습니다. 회사가 알려 주지 않은 값은 0으로 채우지 않고 필드를 뺍니다. |
| `cards` | 근거 카드 목록입니다. `path_kind=risk`는 근거가 뒷받침하는 관계, `provenance`는 공시에서 원문 구간까지 이어지는 출처 경로를 뜻해요. |
| `pledged_total` | 담보로 맡긴 주식의 합계를 물었을 때만 값이 있고, 다른 질문에서는 `null`입니다. `status`가 `answered`이면 `value`(적힌 합계), `row_sum`(계약별 주식 수의 합, 비교하지 못하면 `null`), `contracts`(계약 수), `decision`과 출처 공시를 읽습니다. `decision`은 두 값이 같으면 `supported`이고, 다르거나 비교하지 못하면 `qualified`입니다. `undecided`는 질문에 맞는 합계를 하나로 정하지 못했다는 뜻이고, `not_stored`는 기준일까지 나온 합계를 저장하지 않았다는 뜻입니다. `not_collected`는 기준일이 보고서를 모은 마지막 날(`until`)보다 늦다는 뜻입니다. `not_connected`는 사실 DB를 읽지 못했다는 뜻이에요. 원문 스냅샷을 읽지 못한 응답에는 이 필드가 없습니다. [규칙](../adr/4001-deterministic-facts.md) |
| `selected` | Qwen이 고르고 서버가 원문과 대조한 인용입니다. 모델이 고른 순서대로 담고, 고른 것이 없으면 필드가 없습니다. 필드는 카드의 인용과 같고 `later_days`가 더 있습니다. `later_days`는 인용문에 적힌 날짜 중 기준일보다 뒤의 날짜이며, 없으면 빈 배열입니다. |
| `filing_words` | 질문에 나온 말에 해당하는 공시의 항목 이름입니다. 검색과 순위에 함께 썼으므로 질문 아래에 표시하세요. 해당하는 이름이 없으면 빈 배열이고, 적격 근거가 없어 검색하지 않은 응답에는 필드가 없습니다. |
| `closest` | 서버가 질문과 가까운 순서로 추린 원문입니다. 질문과 겹치는 글자, 질문이나 `filing_words`에 나온 항목 이름, 얼마나 언제를 물었을 때 숫자가 많은지를 함께 봅니다. 최대 세 개이고 필드는 `selected`와 같습니다. 검색 서버나 Neo4j가 응답하지 않아도 담습니다. 모델이 고른 답이 아니므로, `selected`가 없을 때 그 사실을 적은 설명과 함께 표시하세요. |
| `warnings` | 근거 누락, 조회 실패, 생성 유보 등 화면에 전달할 한국어 안내 목록입니다. |

2019-03-18 예제의 전체 응답 중 확인할 값은 아래와 같아요. 표의 점 표기는 JSON 필드를 따라가는 경로입니다.

| 경로 | 실제 값 |
| --- | --- |
| `coverage.etl.status` | `ready` |
| `coverage.evidence.status` / `available` | `no_evidence` / `0` |
| `coverage.openai.status` / `coverage.qwen.status` | `not_run` / `not_run` |
| `cards` | `[]` |
| `warnings[0]` | 선택한 기업과 기준일에 적격 원문 근거가 없어 판단을 유보합니다. |

근거가 있는 카드에는 `graph_path`, `citations`, `mitigations`, `uncertainty`가 있습니다. 인용의 `evidence_id`, `document_id`, `published_at`, `source_url`, `location`, `quote`로 어느 공시를 가리키는지 확인하세요. `quote`는 원문의 글자 그대로이며, 생년월일과 전화번호로 보이는 숫자만 같은 길이의 별표로 바꿉니다. 원본 바이트 해시는 `source_sha256`, 정규화한 텍스트의 0부터 세는 문자 구간은 `source_span=[start,end)`로 표현합니다. JSON 값 자체는 두 정수의 배열이며 끝 위치 문자는 제외해요. `page`, 해시와 구간은 해당 위치 정보가 있을 때 들어갑니다. `line_starts`는 인용문에서 표의 행이 시작하는 자리이고, 표에서 온 인용에만 있습니다. 자리는 유니코드 문자 단위로 세므로, JavaScript에서는 문자열을 `Array.from`으로 나눈 뒤에 쓰세요. `names_above`는 인용한 행이 있는 표의 제목과 단위, 열 이름, 항목 이름 가운데 인용문에 없는 것을 담은 목록이고, 모두 인용문에 있으면 필드가 없습니다. `generated_claims`는 검증된 생성 결과가 카드와 연결됐을 때 사용하세요. 검증된 Qwen 응답은 `coverage.qwen.status=verified`로 식별합니다. [인용과 응답 조립](../../src/riskgraph/application/analysis.py), [DB의 원문 구간](database.md)

## 실패 처리와 계약 테스트

| 관측 결과 | 클라이언트 처리 |
| --- | --- |
| HTTP 200, `cards=[]` | `coverage`와 `warnings`를 표시합니다. 적격 원문 부재, 검색 실패, 경로 부재 등을 구분할 수 있어요. |
| HTTP 200, 카드가 있고 모델 단계 미검증 | 카드의 원문과 관계 경로를 표시하고 모델 상태를 함께 보여 주세요. |
| HTTP 422, `detail` 배열 | 입력 오류가 난 필드를 수정합니다. 검색과 모델 호출 전에 입력 검사가 끝나요. |
| HTTP 503, `detail` 문자열 | 요청 처리 또는 준비 검사에서 예외가 났습니다. `/ready`와 로컬 서비스 상태를 확인하세요. |

현재 OpenAPI에서 분석 성공 응답은 일반 객체로 선언되어 있습니다. 카드와 단계별 필드 동작은 아래의 테스트와 서비스 구현에서 확인해요. 계약을 바꾸면 입력 검증, 정상 전달, 유보와 장애 응답을 함께 점검합니다. [HTTP 계약 테스트](../../tests/integration/test_api.py), [유스케이스 테스트](../../tests/unit/test_analysis.py)
