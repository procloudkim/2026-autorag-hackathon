# RiskGraph

RiskGraph는 질문의 분석 기준일까지 공개된 금융 공시와 보고서를 탐색합니다. 기업과 기준일을 선택하면 원문 근거, 위험이 발생하는 조건, 반증과 확인할 수 없는 부분을 한 화면에서 검토할 수 있습니다.

| 사례 | 기본 분석 기준일 | 확인할 질문 |
| --- | --- | --- |
| 신라젠 | 2019-07-10 | 임상 무용성 평가와 전환사채 수익률은 어떤 조건으로 연결되는가? |
| 태영건설 | 2023-06-30 | PF 보증 부담과 이를 완화하는 근거는 무엇인가? |
| 영풍제지 / 대양금속 | 2023-08-31 | 최대주주의 주식담보계약은 지분에 어떤 조건부 영향을 줄 수 있는가? |

## 로컬 기동

저장소 루트에서 실행합니다. 검증 환경은 WSL Linux x86_64, Python 3.15.3, 프로젝트 잠금 파일에 명시된 CPU 패키지입니다. 새 환경의 Python 의존성은 `uv sync --locked`로 설치합니다. 기존 개발 환경에서는 아래 명령이 같은 `.venv`를 사용합니다.

1. 공개 원문과 그래프를 준비합니다. 기존 Neo4j와 AutoRAG Lite가 실행 중인 환경을 사용합니다. Compose의 Neo4j 인증 경로 및 볼륨은 [서비스 구성](docker-compose.yml), 적재 대상과 원문 출처는 [데이터 계약](data/README-dev03.md)에 있습니다.

   ```bash
   .venv/bin/python -B db/scripts/dev03_evidence.py fetch
   .venv/bin/python -B db/scripts/dev03_evidence.py load
   ```

2. API를 기동합니다. 대화형 API 명세는 로컬 `http://127.0.0.1:8000/docs`에서 열 수 있습니다.

   ```bash
   PYTHONPATH=src .venv/bin/python -m uvicorn riskgraph.api:app --host 127.0.0.1 --port 8000
   ```

3. 별도 터미널에서 화면을 기동하고 `http://127.0.0.1:8501`을 엽니다. 기업, 기준일, 질문을 확인한 뒤 **근거 분석**을 누르세요.

   ```bash
   PYTHONPATH=src .venv/bin/python -m streamlit run src/riskgraph/ui.py --server.address 127.0.0.1 --server.port 8501
   ```

화면은 FastAPI의 `POST /analyze`를 호출하고, API는 `riskgraph.application.analysis.analyze(company, cutoff, question)`에 전달합니다. 날짜 형식은 `YYYY-MM-DD`입니다. 아래 요청은 화면과 같은 경로를 사용합니다.

```bash
curl --fail-with-body -sS http://127.0.0.1:8000/analyze \
  -H 'Content-Type: application/json' \
  -d '{"company":"신라젠","cutoff":"2019-07-10","question":"무용성 평가가 전환사채 상환 부담에 미치는 조건은?"}'
```

응답의 `cards`에는 근거 카드가, `coverage`와 `warnings`에는 데이터 범위와 실행 제약이 담깁니다. Qwen 인증은 팀원이 로컬 터미널에서 `environment/qwen-setup`으로 등록합니다. 해당 요청에서 실제로 호출했는지는 분석 결과의 실행 상태로 확인합니다.

## 재현

```bash
.venv/bin/python -B -m pytest -q tests/integration/test_api.py tests/integration/test_ui.py
RISKGRAPH_LIVE_E2E=1 .venv/bin/python -B -m pytest -q tests/integration/test_live_analysis.py
```

첫 명령은 입력 검증과 화면 동작을 격리해 검사합니다. 두 번째 명령은 기동 중인 API에 세 사례와 첫 공시 하루 전 질의를 보냅니다. 서비스 주소를 바꿀 때는 UI와 실제 E2E에 같은 `RISKGRAPH_API_URL`을 설정합니다. [제품 명세](PRD.md), [설치 및 환경 실측](docs/implementation-readiness.md)
