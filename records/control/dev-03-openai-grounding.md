State: VERIFIER_READY_OPENAI_PRODUCT_PENDING

# DEV-03 OpenAI → Qwen 인용 검증

검증 대상은 RiskGraph 제품의 `POST /analyze`입니다. 독립 모델 API 호출은 별도로 수행하지 않았습니다. 사용자 인계에 따르면 gpt-6-luna 독립 호출은 이미 PASS입니다. 이것을 제품 통합 PASS로 사용하지 않습니다.

## 공식 DART 원문 범위

접수번호 20230818000424, 문서번호 9398790, 공개일 2023-08-18 KST. 원문 HTML의 DOM 텍스트에 공백을 한 칸으로 통합한 문자열을 기준으로 0-based 문자의 반열린 구간을 적었습니다. 모델 출력은 그 결과와 정확히 대조하며 모델 출력의 공백을 다시 정규화하거나 생략 구간을 이어 붙이지 않습니다. 로컬 원본 두 파일의 SHA-256도 대조합니다.

| 근거 ID | 원문 위치 | 허용 최대 구간과 예시 후보 |
| --- | --- | --- |
| `YP-DART-20230818000424-COVER` | 표지 요약정보, eleId 1. [DART 원문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=1&offset=786&length=5286&dtd=dart3.xsd) | [149, 198). 보고자에서 최대주주까지. 발행회사명과 최대주주 관계 후보는 [170, 198)입니다. |
| `YP-DART-20230818000424-PLEDGE` | 제2부 2. 보유주식등에 관한 계약, eleId 15. [DART 원문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd) | [0, 708). 계약 여부 및 계약 내용. 첫 행의 근질권과 주식담보 후보는 [261, 298)입니다. |

OpenAI 검증 통과 항목은 제품 응답의 `coverage.openai.verified_evidence[]`에 `{evidence_id, quote}`로 노출하는 계약을 제안합니다. 동일 ID의 공식 원문 범위 안에 연속하는 문자열만 허용합니다. Qwen의 `cards[].generated_claims[]` 및 `coverage.qwen.verified_excerpt`는 OpenAI가 통과시킨 동일 ID와 연속 문자열 범위에 포함되어야 합니다. 공식 원문에 실제로 존재하더라도 OpenAI가 선택하지 않은 부분은 Qwen 출력을 검증하는 데 사용하지 않습니다. 검증된 두 단계 상태와 실제 출력을 함께 요구합니다.

## 실행

```bash
.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/verification/test_release_grounding.py
RISKGRAPH_GROUNDING_LIVE=1 .venv/bin/python -B -m pytest -q -p no:cacheprovider tests/verification/test_release_grounding.py -k before_publication
RISKGRAPH_GROUNDING_LIVE=1 RISKGRAPH_API_URL=http://127.0.0.1:8000 .venv/bin/python -B -m pytest -q -p no:cacheprovider tests/verification/test_release_grounding.py -k openai_to_qwen
```

- 오프라인 11건 통과, 실제 API를 명시적으로 켜는 두 건은 기본 실행에서 제외했습니다. 별도 응답 검사기에 대해 문자열 이어 붙이기, 교차 근거 ID, 원문에는 있으나 OpenAI가 미선택한 구간, 노출된 Qwen 인용 불일치, 기준일 불일치, 표시 인용 없음이 모두 거부됐습니다.
- 제품 `/analyze` 라우트와 현행 Analysis를 실제로 실행하고 외부 포트만 대체한 두 테스트에서 정확한 Qwen 인용은 노출됐고 잘못된 ID에 붙인 인용은 `unverified_output`이며 표시된 생성 인용이 없었습니다. 두 테스트는 실제 제공자 응답이나 제품 OpenAI 단계의 실측이 아닙니다.
- 실행 중인 로컬 제품 API에서 공개 전날 제어 1건을 별도 실행해 카드가 없고 OpenAI 및 Qwen 호출 상태가 노출되지 않는 것을 확인했습니다. 공개 당일 긍정 통합 테스트는 현재 코드에 OpenAI 제품 경로가 없어서 기동되지 않았습니다. 래퍼가 연결된 출시본에서 세 번째 명령을 한 번 실행해 판정합니다.
- 웹 공개와 공식 제출은 별도 승인 경계입니다. 이번 변경 범위는 검증 코드와 인계입니다.
