# RiskGraph

RiskGraph는 개인투자자가 **기업의 과거 공시에서 주의 키워드를 찾아 주의해서 볼 기업을 걸러 내고, 그 근거를 원문에서 확인하는 도구**입니다. 횡령 및 배임, 불성실공시법인 지정, 큰 채무보증, 전환가액 하향 같은 기록을 분석 기준일까지 공개된 공시에서만 찾습니다. 예를 들어 영풍제지의 담보계약을 찾으면 주식을 담보로 맡긴 회사, 담보 주식 수, 해당 내용이 적힌 공시 표를 함께 볼 수 있어요.

**[공개 앱에서 질문하기](https://riskgraph-live.vercel.app/) | [한국어 데모 보기, 2분 34초](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c)**

[개발 포트폴리오와 당일 회고](docs/portfolio/README.md)

## 영풍제지 사례 따라 하기

1. 공개 앱에서 **영풍제지**를 선택하고 분석 기준일을 **2023-08-31**로 설정하세요. 이 날짜에 공개된 자료까지 검색에 포함합니다.
2. **“최대주주가 담보로 맡긴 영풍제지 주식은 모두 몇 주인가요?”**라고 질문합니다.
3. 결과의 **공시 근거**에서 2023-08-18 담보계약표를 열어 마지막 합계 행을 확인하세요. 공개 앱에서 이 질문을 검증했을 때, Qwen의 첫 인용은 별도 차입의 **465,000주**였습니다. 같은 결과의 담보계약표에는 두 번째 계약 **8,325,000주**, 다섯 계약 합계 **13,256,667주**가 기재돼 있어요. 담보권의 실제 행사 여부는 별도 자료가 필요합니다. [금융감독원 DART 계약표](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd)

| 이용 경로 | 할 수 있는 일 |
| --- | --- |
| [공개 앱](https://riskgraph-live.vercel.app/) | 신라젠, 태영건설, 영풍제지, 대양금속 중 한 곳을 골라 질문하고 인용 원문을 엽니다. Vercel이 요청을 접수하고 WSL 분석 서버가 응답해요. |
| [데모 영상](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c) | 로그인 없이 영풍제지 질문, 원문 대조, 사례 라이브러리와 스크리너의 실제 조작을 봅니다. 1분 34.4초부터는 60초 서비스 해설이 이어져요. |
| [로컬 리서치 워크스페이스](docs/workspace.md) | WSL에서 공시 시간선과 관계 그래프를 탐색하고, 검증 사례 3건을 열거나 공시 제목으로 기업을 선별합니다. |

## 주의 기업 걸러 내기 (로컬에서 진행 중)

공개 앱은 네 기업의 근거 검색까지 제공합니다. 아래는 로컬 데이터와 스크립트로 만든 결과이고, 화면에는 아직 연결하지 않았어요. [결과와 한계](docs/benchmark/facts.md) | [결정 기록](docs/adr/4002-watch-companies-and-behaviour-cases.md) | [용어](GLOSSARY.md)

| 단계 | 방법 | 지금까지의 결과 |
| --- | --- | --- |
| 숫자는 DB가 답한다 | 공시 표를 행 단위로 읽어 사실로 저장하고, 정정 공시가 나오면 그날부터 값을 대체합니다. 모델은 숫자를 쓰지 않아요. | 공시 1,352건에서 사실 55,388건. 정정으로 바뀐 1,033쌍 모두 기준일에 맞는 값 |
| 못 읽은 표는 AI가 가리키고 규칙이 검증한다 | 모델은 칸 번호만 가리키고, 규칙을 통과한 값만 저장합니다. | 가리킨 6,993건 중 6,173건 통과. 표 행 적용률 89.0%에서 93.4%로 |
| 행동 사례를 쌓는다 | 채무보증, 금전대여, 전환가액 하향 등 13가지 결정을 기록하고, 서식에 크기 값이 있으면 함께 적습니다. 판정이 아니라 기록입니다. | 217건, 기업 157곳 |
| 주의 기업을 뽑는다 | 3년치 공시 제목에서 주의 키워드를 찾고, 상장폐지된 기업도 포함합니다. | 2,787곳 중 429곳 |

## 공시 한 건이 답변이 되기까지

공식 문서에서 공개일, 본문, 표를 읽어 **DuckDB**에 저장합니다. **Neo4j**에는 문서의 어느 구간이 기업이나 계약 사이의 관계를 뒷받침하는지 기록해요. 질문이 들어오면 기업과 기준일로 사용할 수 있는 문서를 제한합니다. 화면의 근거 카드에서 인용문, 문서 안의 위치, 공식 원문 링크를 확인할 수 있습니다. [ETL 실행 결과](docs/graph-etl-results.md) | [DB 구조와 쿼리](docs/development/database.md)

| 도구 또는 모델 | 실제 사용 위치 | 확인 자료 |
| --- | --- | --- |
| **AutoRAG Lite** | `minsync-bm25`로 공시 원문 구간을 검색합니다. 영풍제지 시연에서는 후보 8개를 반환했고, 서비스가 그래프 관계와 함께 대조했어요. | [영상 0:47.8부터](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4?v=a406e17f8f6c#t=47.8,52.9) |
| **OpenAI `gpt-6-luna`** | 검색한 공시 구간 가운데 실질적인 근거가 담긴 것을 고릅니다. 이 단계에는 질문 문장을 보내지 않고, 서비스는 선택된 문자열을 보관한 원문 위치와 대조해요. | [실제 요청의 인용 검증](docs/evidence/shillajen-model-citations.json) |
| **행사 Qwen `qwen3.7-plus`** | 원문과 대조한 후보에서 답변에 붙일 인용을 선택합니다. 요청별 모델 ID와 호출 결과를 실행 기록에서 볼 수 있습니다. | [영상 0:56.7부터](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4?v=a406e17f8f6c#t=56.7,65.8) |
| **Qwen `qwen3-tts-flash`** | 데모의 광고와 해설 대사를 한국어 여성 음성 `Serena`로 합성했습니다. | [편집 기록](docs/evidence/campaign/edit.md) |

## 데이터 범위와 평가

| 무엇을 셌는가 | 결과 | 해석 |
| --- | ---: | --- |
| 공시 본문과 보고서 | 문서 ID 36개, 원문 구간 180개 | 같은 발행물이 KIND와 DART에 함께 실린 경우를 한 번 세면 독립 발행물은 35건입니다. 180개 구간 모두 보관한 원문에서 지문과 문자 위치를 대조했어요. [데이터 명세](DATA_MANIFEST.md) |
| 세 사례의 핵심 근거 검색 | 키워드 검색 2/5, BM25만 2/5, BM25와 그래프 결합 4/5 | 세 질문에 대해 미리 지정한 근거 5개 중 최종 인용에 포함된 수입니다. 정답 5개가 모두 그래프 간선의 근거여서 그래프에 유리한 비교였어요. 조각이 바뀌어도 채점할 수 있는 질문 세트로 다시 재고 있습니다. [평가 설계와 사례별 결과](EVALUATION.md), [검색 실험](docs/benchmark/README.md) |
| 로컬 스크리너의 공시 목록 | 858개사, 공시 1,972건 | 2023-08-18부터 08-31까지 유가증권시장과 코스닥 공시를 **제목과 접수일**로 분류합니다. 본문과 관계를 검증한 기업은 위 공개 앱에서 선택하는 네 곳입니다. [스크리너 데이터 범위](docs/workspace.md) |

## 로컬에서 실행하기

WSL 저장소 루트에서 시작합니다. 프로젝트가 검증한 조합은 Python 3.15.3과 `uv.lock`에 고정된 패키지입니다. 아래 테스트는 모델 키 없이 실행할 수 있어요. [설치와 첫 실행](docs/development/stack-and-setup.md)

```bash
uv sync --locked --group dev
.venv/bin/python -B -m pytest -q tests/integration/test_api.py tests/integration/test_ui.py
```

실제 공시로 질문하려면 설치 가이드에 따라 **Neo4j, AutoRAG Lite, 원문 저장 폴더**를 먼저 준비합니다. 다음 명령이 세 사례의 원문을 취득하고 그래프와 검색 인덱스를 만듭니다. 준비가 끝나면 워크스페이스를 실행해 `http://127.0.0.1:8600`을 여세요. 외부 모델을 쓰는 분석의 키 설정과 기본 API, Streamlit 실행 명령도 설치 가이드에 있습니다.

```bash
.venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --public-filings \
  --as-of '신라젠=2019-07-10' --as-of '태영건설=2023-06-30' --as-of '영풍제지=2023-08-31'

RES_OPTIONS="edns0 attempts:1 timeout:2" PYTHONPATH="$PWD/src" \
  .venv/bin/python -m uvicorn riskgraph.workspace_api:app --host 127.0.0.1 --port 8600
```

[개발자 가이드](docs/development/README.md) | [아키텍처](ARCHITECTURE.md) | [HTTP API](docs/development/api.md) | [공개 앱 배포와 복구](deploy/README.md) | [설계 결정](docs/adr/) | [제품 명세](PRD.md)
