# 리서치 워크스페이스

RiskGraph의 소비자용 화면입니다. 기존 Streamlit 화면은 질문 폼 하나로 구성돼 있어요. 워크스페이스는 같은 활성 스냅숏과 같은 분석 API 위에서 기업 탐색, 패턴 스크리너, 사례 라이브러리를 한 화면에 묶습니다. 기존 `POST /analyze`, Streamlit 화면, ETL은 그대로 동작합니다.

## 실행

저장소 루트에서 실행합니다. 활성 스냅숏이 준비돼 있어야 하고, 질문 분석에는 [실행 안내](../README.md)의 Neo4j와 AutoRAG Lite가 필요해요.

```bash
(cd frontend && npm ci && npm run build)
RES_OPTIONS="edns0 attempts:1 timeout:2" PYTHONPATH="$PWD/src" \
  .venv/bin/python -m uvicorn riskgraph.workspace_api:app --host 127.0.0.1 --port 8600
```

`http://127.0.0.1:8600`을 엽니다. 같은 프로세스가 화면과 API를 함께 제공하므로 별도 주소 설정이 없습니다. 화면을 수정할 때는 `frontend`에서 `npm run dev`를 실행하세요. 개발 서버가 `/api` 요청을 8600으로 넘깁니다.

## 화면

| 탭 | 사용자가 하는 일 | 데이터 |
| --- | --- | --- |
| 기업 탐색 | 기업과 분석 기준일을 고르고 공시 타임라인, 관계 그래프, 원문 근거를 함께 봅니다. 하단 입력란에서 질문하면 근거 카드와 실행 증빙이 열려요. | `GET /api/v1/workspace`, `POST /api/v1/ask` |
| 스크리너 | 공시 활동 유형을 고르고 최소 일치 수를 정해 기업을 정렬합니다. 행을 펼치면 일치한 공시와 원문 링크가 보입니다. | `GET /api/v1/screener` |
| 사례 라이브러리 | 원문과 기준일을 검증한 세 사례를 열고, 같은 활동 유형으로 스크리너를 실행합니다. | `GET /api/v1/cases` |

질문 분석 결과 위에는 AutoRAG 검색 방식과 지연, OpenAI와 Qwen의 응답 모델, HTTP 상태, 인용 검증 상태가 표시됩니다. 같은 요청의 증빙 JSON도 저장할 수 있어요.

## API

모든 조회는 `as_of`(형식 `YYYY-MM-DD`)를 받고 공개일이 기준일 이하인 문서만 돌려줍니다. 기준일 당일 공시는 포함하고 다음 날 공시는 제외해요. 기업별 적격 문서 규칙은 `Analysis.analyze`와 같고, 두 구현이 같은 문서 집합을 내는지 계약 테스트로 고정했습니다.

| 메서드와 경로 | 응답 |
| --- | --- |
| `GET /api/v1/companies` | 활성 스냅숏 정보와 조회 가능한 기업, 기본 기준일 |
| `GET /api/v1/workspace?company&as_of` | 기준일 이내 문서, 관계, 검증된 원문 인용, 범위 수치 |
| `GET /api/v1/screener?as_of&conditions&min_matches` | 활동 유형별 일치 기업. 서로 다른 일치 조건 수, 최근 일치일 순으로 정렬 |
| `GET /api/v1/cases` | 검증된 세 사례와 기준일 시점의 문서 수, 활동 유형 |
| `POST /api/v1/ask` | 기존 분석 결과에 화면 표시 보류 규칙과 공개 증빙을 적용한 응답 |

잘못된 날짜나 알 수 없는 조건 코드는 422를 받습니다. 내부 오류는 원인을 노출하지 않는 503으로 응답해요. 근거 ID만으로 인용을 조회하는 경로는 두지 않았습니다. 기준일과 기업 조건을 우회하는 통로가 되기 때문이에요.

## 구조

| 계층 | 파일 | 책임 |
| --- | --- | --- |
| 도메인 | `src/riskgraph/domain/disclosure_patterns.py` | 공시 제목을 활동 유형으로 분류하고 기업을 정렬하는 순수 규칙 |
| 도메인 | `src/riskgraph/domain/case_library.py` | 검증된 세 사례 |
| 유스케이스 | `src/riskgraph/application/workspace.py` | 기준일 적격 판정과 화면별 읽기 모델 조립. 저장소 접근은 포트로 정의 |
| 어댑터 | `src/riskgraph/adapters/workspace_runtime.py` | 기존 `LocalAnalysisPorts`로 스냅숏을 읽고 원문 SHA-256 검증을 거친 발췌만 전달. 스냅숏 단위 캐시 |
| 진입점 | `src/riskgraph/workspace_api.py` | 라우트, 입력 검증, 정적 화면 제공 |
| 화면 | `frontend/` | React, TypeScript, Vite, Tailwind CSS, Apache ECharts, Cytoscape.js |

## 표시 원칙

- 화면의 모든 문장과 수치는 API 응답에서 옵니다. 원문 인용은 텍스트로만 그리고, 링크는 `http`와 `https` 주소만 엽니다.
- 위험 점수와 등급을 만들지 않습니다. 스크리너의 일치 수는 공시 제목 기준의 결정론적 분류 결과이며 위법 가능성이나 확률을 뜻하지 않아요.
- 기준일 이내 문서가 없는 기업은 "문서 없음"으로 따로 표시합니다. 기록이 없다는 사실을 안전하다는 뜻으로 쓰지 않습니다.
- 계보가 맞지 않는 카드는 Streamlit 화면과 같은 규칙으로 표시를 보류합니다.
- 화면 하단에 투자 권유가 아니라는 안내를 고정했습니다.

## 현재 한계

- 조회 대상은 활성 스냅숏의 네 기업(신라젠, 태영건설, 영풍제지, 대양금속)입니다. 스크리너는 이 범위에서 방식을 보여주는 단계예요.
- 활동 유형은 공시 제목으로 분류합니다. 본문 사건 추출 기반의 조건과 시장 전체 공시 목록은 연결하지 않았습니다.
- 검증된 시세 데이터가 없어 주가 차트는 제공하지 않습니다.
- 관계 그래프는 스냅숏 창고의 기준일 이내 관계를 그립니다. 질문 분석의 두 단계 경로는 기존과 같이 Neo4j에서 조회해요.
- 사례 라이브러리는 PRD의 세 사례만 싣습니다. 추가 후보는 원문과 법적 상태를 검증한 뒤에 넣습니다.
- 글꼴은 외부 CDN에서 받습니다. 연결이 없으면 시스템 글꼴로 표시됩니다.

## 검증

```bash
.venv/bin/python -B -m pytest -q tests/unit/test_disclosure_patterns.py tests/unit/test_workspace.py \
  tests/integration/test_workspace_api.py
```

세 테스트 파일은 대역 포트만 사용하므로 스냅숏과 외부 서비스 없이 실행됩니다.
