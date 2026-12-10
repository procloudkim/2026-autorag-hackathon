# 2005 DART 근거와 제품 생성 단계의 독립 검증

State: RECORDED

2026-12-10 KST, DEV-03과 GOV-01. 사용자의 역할 분배에 따라 coder2가 검증과 평가만 맡았습니다. 작업 결과 뒤 기록한 결정입니다. 관련 결정은 [ADR 2003](2003-product-evidence-graph-and-comparison.md)과 [ADR 2004](2004-web-evidence-and-capture-boundary.md)입니다.

| 결정 | 상태 | 대표 범주 | 선택과 이유 | 검증과 영향 |
| --- | --- | --- | --- | --- |
| 2005.01 | 채택 | 데이터/시점/평가 | 2023-08-18 DART 표지 및 계약표의 두 근거 ID에 대해 해시로 고정한 공개 원문에서 독립적으로 문자 범위를 계산합니다. | 제품의 발췌 결과를 자체 정답으로 사용하면 전처리나 선택의 오류를 함께 놓칠 수 있습니다. [원문 판정기](../../tests/verification/grounding_contract.py) |
| 2005.02 | 채택 | 작업/검증 | 정확한 인용과 불일치 거부를 분리하고 실제 라우트의 출판 전날 제어와 제공자 대역 테스트를 따로 판정합니다. | 오프라인 11건, 실제 로컬 공개 전날 1건을 관측했습니다. 동일 ID의 OpenAI 선택 문자열을 벗어난 Qwen 인용은 독립 게이트에서 실패합니다. [검증 테스트](../../tests/verification/test_release_grounding.py) |
| 2005.03 | 보류 | 작업/검증 | 출시본의 공개 당일 실제 OpenAI → Qwen 긍정 판정은 두 단계의 제품 호출과 검증된 인용 노출을 확인한 뒤 기록합니다. | 독립 모델 호출 PASS와 대역 결과를 출시본 통합 결과로 합산하지 않습니다. [인계 및 명령](../../.scratch/control/dev-03-openai-grounding.md) |
