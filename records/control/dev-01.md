State: GRAPH_ETL_VERIFIED_PUBLICATION_HELD

# DEV-01 및 GRAPH-ETL 총괄 인계

2026-12-10 KST. 우선순위는 RiskGraph의 원문 데이터 파이프라인입니다. 제품의 Streamlit, FastAPI, 공시 카탈로그 통합, 재현 레시피, 독립 서비스 검증과 공통 인계는 총괄 소유입니다. RAG-codeer-2는 구조 추출 및 DB 적재, RAG-coder는 실행에 고정된 조회와 생성 모델을 소유합니다. Windows는 결과를 독립 감사합니다. 해커톤제출관리는 별도 운영 공간을 소유합니다. 이 인계는 영상 제작 재개, 공개나 제출 승인이 아닙니다.

- **재현**. [README](../../README.md)의 hydrate → rebuild 한 번으로 원문, 6개 영속 테이블, 그래프, 검색 범위와 활성 포인터를 구성합니다. 원천 파일은 `corpus/` 또는 무시된 작업 공간에만 둡니다. 모델 키는 ETL에 필요하지 않습니다. 옛 `fetch/load` 수기 경로를 제품에 연결하지 않습니다.
- **결과**. [실측 보고서](../../docs/graph-etl-results.md)와 [문서별 수치 및 각 카드의 출처](../../docs/evidence/graph-etl-verification.json). `graph-etl-audit/recipe-product.json`, `recipe-audit.json`, `recipe-repeat.json`은 공식 재취득, 양쪽 독립 적재, 증분 0의 로컬 영수증입니다. 운영 `.scratch/dev03-etl/active.json`은 읽기 전용 `serving.duckdb`를 가리킵니다.
- **제품**. WSL 루프백 8000 FastAPI 및 8501 Streamlit. 네 개 Streamlit 제출은 정상 HTTP, 실제 AutoRAG 및 Neo4j를 거쳤습니다. 영풍제지 9/9 후보, 신규 신라젠 실제 납입 공시, 초기 3개 사례를 각 요청에서 검사했습니다. 구형 서버 프로세스를 교체해 정상 포트의 실행 ID가 활성 스냅샷과 일치하도록 시정했습니다. 검사용 변형 API는 실험 후 종료했습니다.
- **반례와 정본**. 기본 대조군은 원문 한 곳을 변경하면 8→7관계, 확대 자료는 176→175관계였습니다. 실제 Neo4j SHA를 바꾼 별도 namespace에서 그래프 불일치와 카드 0을 확인하고 원래 해시로 복구했습니다. 수기 정본, PRD와 기존 그래프의 지문은 보존됐습니다.
- **TDD**. 구형 카드의 노출, 교차 스냅샷, 관계 종류 및 SHA 불일치, 검증 구간을 버리는 다운로드, 기준일 이후 입력 및 기업코드 불일치를 각각 조사했습니다. 실제 red를 본 테스트에만 red 이력을 붙였습니다. 일괄 적재 후 원문·DB·API 대조는 통합 실측입니다. GitHub private 검사와 로컬 실행을 나눠 판정합니다.
- **재현 명령**. `RISKGRAPH_FILING_CATALOG=.scratch/dart-filings/as_of/document-inputs.jsonl RISKGRAPH_ETL_RAW=.scratch/dev03-etl/raw RISKGRAPH_LIVE_E2E=1 .venv/bin/python -B environment/ci-gate.py`. 공식 레시피로 기본 원본까지 취득한 뒤 실행합니다. 운영 URI와 기준일 사례는 README에 있습니다.
- **결정 및 미결**. 총괄 [0007](../../docs/adr/0007-product-integration-and-source-provenance.md), 데이터 [2006](../../docs/adr/2006-raw-filing-etl-and-lineage.md), 응답 계약 [1003](../../docs/adr/1003-etl-lineage-and-provider-grounding.md). 28개 공시는 출처 경로까지 지원합니다. 전체 PRD 정량평가와 현장 제출 판정은 이번 ETL 실측 범위 밖입니다. 공개 가능 레시피는 `data/filing-recipe/hydrate.py`, `source-catalog.jsonl`, `README.md` 세 파일입니다. 추가 영상과 외부 공개는 보류합니다.

## 최종 재현 및 CI

- private PR `3c97b563`에서 레시피 3개의 blob과 WSL 검토본이 일치함을 확인했습니다. Git 트리를 새 경로에 풀어 빈 원문 폴더에서 재취득했습니다. `graph-etl-audit/private-checkout-3c97b56-{hydrate,rebuild,repeat}.json`에 34공시, 활성 스냅샷 일치와 재실행 증가 0을 기록했습니다. 중간에 지문 이름의 캐시를 원본 파일명 입력으로 지정한 별도 명령은 파일을 찾지 못해 실패했습니다. README의 동일한 `--fetch` 명령을 반복한 실측은 통과했습니다.
- 모델 검사를 제외한 초기 `full-live-gate.log`는 100개 통과, 2개 생략. 모델까지 켠 `all-live-final.log`는 105개 통과와 추가 적격 ID 검증 실패 1개. 검증 계약 수정 후 `RISKGRAPH_GROUNDING_LIVE=1`도 켠 전체 `graph-etl-audit/all-live-oracle-recheck.log`는 108개 및 하위 검사 15개 통과, 두 DB 결과 42. 실패와 시정 실행을 따로 보존했습니다.
- [비공개 PR CI](https://github.com/procloudkim/2026-autorag-hackathon/actions/runs/48490776267) 성공 후 Git 발행 담당이 `df8fb413`으로 병합했습니다. 공식 원문 재취득과 실제 모델 호출 수치는 WSL에서 실측했습니다.
- 병합 커밋 `df8fb413`의 비공개 main CI도 성공했습니다. [병합 커밋 검사](https://github.com/procloudkim/2026-autorag-hackathon/actions/runs/48490965193)

## 기업 검색부터 후속 질문까지

2026-12-10 16:00 KST. 영풍제지 `00141404`로 Windows Chrome 검색 및 선택 → 공시 공개일/기준일 → 카드 3 → DART 원문 → 후속 질문과 같은 기준일의 새 영수증을 실측했습니다. 별도 영상 촬영이나 가격 데이터는 사용하지 않았습니다. [화면 동작 및 실행 ID](../../docs/graph-etl-results.md). DEV-04에 로컬 UI, 상태 및 준비 URL, 재현 명령과 조작 순서를 전달했습니다. 개발 파일은 `src/riskgraph/{api,ui,presentation}.py`, UI 및 API 통합 테스트, README, ADR 0007.14입니다. 실행 증거는 `graph-etl-audit/demo-flow.json`입니다.

화면 통합 뒤 공개일이 다른 중복 인용 ID도 거부하도록 검사를 추가했습니다. 전체 테스트 중 테스트 함수 소스를 불러오는 화면 대역이 한 차례 실패해 독립 실행 문자열로 수정했습니다. 실서비스와 모델을 포함한 재실행 로그 `graph-etl-audit/demo-flow-recheck.log`는 114개 및 하위 검사 15개 통과, 두 DB는 각각 42입니다. 병합 커밋 `ea297fc5`의 비공개 CI도 통과했습니다. [해당 병합 CI](https://github.com/procloudkim/2026-autorag-hackathon/actions/runs/48491846203)

16:05 KST 신라젠 질문을 Windows Chrome에서 정상 8501→8000 경로로 실행했습니다. 요청 `[private session reference omitted]`의 화면 ID와 다운로드 영수증, 응답 모델, 문자열, 원문 링크, 공개일과 SHA를 대조했습니다. 공식 URL 2개의 원본과 OpenAI 선택 구간 4개 일치, Qwen의 실제 발행금액 및 납입일 인용 일치. [질문, 역할별 모델과 실측](../../docs/evidence/shillajen-model-citations.json). 결정 0007.15.

모델 인용 화면 회귀 포함 기본 검사는 109개와 하위 검사 15개 통과, 선택형 실서비스 테스트 6개 생략, DuckDB와 Neo4j 결과는 42였습니다. 신라젠 모델 실호출은 정상 브라우저와 공식 URL 재조회로 따로 실측했습니다.

## GRAPH-ETL 재확인

원본과 수기 manifest가 없는 격리 프로젝트에서 원천 지문부터 기준일 Neo4j 조회까지 한 명령으로 확인했습니다. 내부 원시 영수증은 `.scratch/graph-etl-confirm-n5LNIX/receipts/`의 `dated-first.json`, `dated-repeat.json`, `dated-final.json`, `variant.json`, `reject.json`, `reject.exit`, `kis-red.log`, `final-tests.log`입니다. 123개 통과, 하위 검사 15개 통과, 선택형 UI 및 모델 실호출 6개 생략. 두 DB 바인딩 42. [공유 가능한 결과](../../docs/evidence/isolated-graph-rebuild.json). 결정은 0007.16/17, 데이터 담당 2006입니다.
