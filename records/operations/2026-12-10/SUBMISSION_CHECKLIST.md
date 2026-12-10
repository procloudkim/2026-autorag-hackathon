# RiskGraph 제출 준비 및 증거표

**제출 상태는 준비 중이며 공식 접수 영수증은 미접수다.** 기존에 공개된 저장소와 Pages의 비로그인 접근, 영상 파일의 SHA-256을 확인했다. 새 영상 제작과 추가 배포는 보류한다. 공식 마감 **17:40 KST**, 내부 접수 목표 17:30 KST. 이메일 기록 동의, 공식 폼 전송과 접수 확인은 사용자 전담이다.

## 1. 참가 자격과 시간

| 항목 | 요구사항 및 현재 증거 |
| --- | --- |
| 트랙과 횟수 | 팀당 한 트랙, 자유 아이디어용 Google Form에 대표자 1회 제출. 운영상 개인 참가, 실제 폼 선택은 사용자 확인 |
| 개발 이력 | 13:00~17:40 KST 개발. 저장소는 당일 신규 생성, 결선 진출 시 13:00 이후 커밋 이력 확인. 사전 작성 서비스 코드, 마감 후 커밋, 타인 결과물은 심사 제외 가능 |
| 저장소 시간 관측 | GitHub 생성 11:53 KST, 초기 11:52 KST 커밋은 `.gitignore`만 추가, 개발 baseline `3613540`은 15:03 KST. 제출 빌드의 전체 변경 이력 적격 여부는 검증 대기 |
| 심사 진행 | 17:40~18:20 서류 및 영상 1차 심사, 트랙별 5팀. 18:20~19:00 결선 발표, 총 10팀에 팀당 3분. 제출 영상으로 시연, 발표자료는 선택이며 제출 폼의 접수 항목에서 제외 |

## 2. 공식 제출물과 폼 필수 항목

단일 답안 문안은 [FORM_DRAFT.md](FORM_DRAFT.md)를 따른다. 공식 폼 「AutoRAG 해커톤 결과물 제출: 자유 아이디어 트랙」의 필수 7개는 원문 질문 6개와 이메일 기록 체크 1개다. Windows 로그인 관측에서 개인은 선택되어 있었고 이메일 체크는 해제, 나머지 필수 입력란은 비어 있었다. 제출 폼 자체의 익명 접근은 미검증이며 영상의 익명 재생 검사는 별도로 수행한다.

| 필수 질문 원문 | 수락 조건 | 상태 |
| --- | --- | --- |
| 이메일 기록 | 최종 접수 시 본인 계정 이메일 기록 동의 확인 | Windows 로그인 폼에서 체크 해제, 사용자 확인 대기 |
| 팀 또는 개인 선택 | 개인 | Windows 로그인 폼에서 개인 선택 표시 |
| 프로젝트 한 줄 소개 | 실제 검증된 세 기업의 사례 및 근거 조회 범위를 한 문장으로 표현 | 문안 후보 준비 |
| GitHub 저장소 링크 (마감 시점 공개 저장소) | README의 문제, 모델, 실행 방법, AutoRAG 위치 | [공개 저장소](https://github.com/procloudkim/2026-autorag-hackathon), [현재 검증한 README](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/README.md) |
| 사용 모델과 용도 | 제품에서 사용한 모델과 용도를 모델별로 기재 | `qwen3.7-plus` 답변 생성, `gpt-6-luna` 원문 선택. 영상 내레이션은 행사 Qwen 음성 API의 `Serena`를 사용했으며 제품 분석 모델과 구분 |
| AutoRAG Agent 사용 위치 (가산점 확인용, 사용하지 않았다면 '없음') | 서비스의 실제 호출 위치와 반환 근거 대조 | 00:47.8~00:52.9 AutoRAG Lite `minsync-bm25` 검색, 같은 요청 Qwen 인용 근거와 일치 |
| 데모 영상 링크 (3분 이하, 바로 재생 가능) | 실제 화면, 익명 재생 | 154.4초. 익명 페이지와 MP4 응답 HTTP 200, 바이트 범위 요청 HTTP 206을 확인했습니다. 공개 MP4는 19,477,268바이트이고 로컬 QA 파일과 SHA-256 `a406e17f8f6caadc7a13cedd096f9ae009f7a0bfb2d5881fb3f43baf477d0dc1`가 일치합니다. 새 Windows Edge 프로필에서 기본 음량에서 가청 오디오 신호와 영상의 마지막 프레임까지 확인했어요. [공개 플레이어](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c) |

발표 슬라이드 및 APK 등 실행 파일은 공식 폼에 첨부하지 않는다. 접수 상태는 사용자가 RiskGraph 접수를 확인한 뒤 갱신한다. 접수 KST 시각을 확인할 수 있으면 함께 기록한다.

## 3. 데이터 및 ETL 제출 증거표

현재 자료는 [DEV-03 기존 실행 인계](../../autorag-hackathon/.scratch/control/dev-03-contract.md), [재현 명령](../../autorag-hackathon/data/README-dev03.md), [정규화 매니페스트](../../autorag-hackathon/data/manifest.jsonl)에서 대조했다. [Windows 독립 ETL 감사 및 DEV-05 시정 인계](../../autorag-hackathon/.scratch/control/dev-05-etl-audit.md)에서 기존 관계가 원문 대신 매니페스트에 의존한다는 반례를 확인했다. **기존 매니페스트 기반 경로의 원문 재현은 FAIL이었다.** 시정본 실측의 명령, 증거와 경로는 아래 표를 참조한다. 공식 폼에는 이 표를 별도 제출물로 추가하지 않는다.

| 단계 | 정확한 명령 또는 입력 | 현재 확인 | 재현 수락에 필요한 증거 |
| --- | --- | --- | --- |
| 수집 | `.venv/bin/python -B db/scripts/dev03_evidence.py fetch` | DEV-03 인계의 공식 원문 5개. KIND 신라젠 공시, 한국신용평가 태영건설 PDF, DART 영풍제지 메인과 공식 뷰어 2개 | 새 격리 환경에서 공식 URL, 취득 시각, HTTP 결과와 5개 SHA-256 대조 |
| 추출 | 위 `fetch`의 원문 위치 검증과 `corpus/dev03/<evidence_id>.txt` 생성 | 기존 인계에서 원문 위치 검증 발췌 7개. 원문과 발췌는 로컬 보관 | 실행 로그와 매니페스트의 근거 ID별 위치, 추출 결과 및 누락 여부 |
| 정규화 | `data/manifest.jsonl`의 문서 버전, KST 공개일, 근거 ID, 원문 위치, 개체 ID와 방향성 관계 | 제출관리의 읽기 전용 집계에서 문서 3개, 근거 7개, 고유 개체 ID 11개, 고유 관계 키 8개. 매니페스트는 입력 선언. Windows 대조에서 원문의 ‘최대주주’를 ‘해당 없음’으로 바꿔도 관계 8개가 그대로였고, 원문을 그대로 둔 매니페스트 관계명 변경은 그래프에 반영됐다. | 정답 관계 없는 입력으로 격리 실행하고, 원문 변경이 정규화된 관계에 반영되는지 증명. 자동 추출과 사전 큐레이션을 구분 |
| 적재 및 재실행 | `.venv/bin/python -B db/scripts/dev03_evidence.py load` | 기존 적재는 두 번 적재 후 관계 8개. Windows가 운영 그래프에서 노드 11개, 관계 8개, 근거 7개를 별도로 조회. DuckDB는 키워드 비교 메모리 DB에서 SHOW TABLES 0개. | 격리 실행의 영구 DuckDB 적재와 Neo4j 쓰기. 1회차와 2회차 실제 개수, 중복과 멱등성, 변경 본문의 관계 갱신, 종료 상태 확인 |
| 기준일 및 원문 역추적 | Neo4j 2-hop 경로와 `evidence_id → document_id → source_url/location` | 기존 실측에서 3개 경로 모두 공개일 하루 전 제외, 공개일 당일 포함. [사례별 공개일과 원문 위치](video/DEV03_CAPTURE_EVIDENCE.md) | 새 그래프에서 같은 경계 테스트, 관계별 근거 ID와 날짜 및 원문 섹션 대조, 제품 UI/API가 같은 근거를 반환하는지 확인 |

기존 evidence 경로는 신라젠 KIND 2019-03-19 §1~4 및 §20, 태영건설 한국신용평가 2023-06-16 PDF 2쪽(주 근거)과 1쪽(완화 근거), 영풍제지 DART 2023-08-18 뷰어 요소 1 및 15다. 각각 시연 기준일은 2019-07-10, 2023-06-30, 2023-08-31이다. 시정본의 격리 영수증은 아래에 추가했다. 제출 빌드에서 같은 활성 ETL과 촬영 결과가 연결되는지는 대조 중이다. 원문 변경 및 재실행 검증에서 관계와 기준일 근거가 올바르게 갱신되며 운영 데이터가 보존됐는지 확인한다.

### 시정본 실측, 15:33~15:36 KST

- 개발팀의 격리 재구축 결과에서 원본 5개와 독립 문서 3건, DuckDB span 11개, 엔티티 11개, 이벤트 4개, 관계 8개를 확인했다. Neo4j는 빈 상태에서 **34노드 및 8관계**가 생성됐고 같은 입력으로 재실행한 증가량은 0이었다.
- 원문 변경 사본에서 **33노드 및 7관계**를 확인했다. 공개일 전일의 경로는 사례별 0, 당일은 사례별 1이었다. 원문 해시와 인용 위치는 별도 영수증에 남아 있다.
- 제품 루프백에서 신라젠 2019-03-18 요청의 HTTP 200, 활성 ETL ready, 카드 0개 및 판단 유보를 별도로 확인했다. 최종 촬영 증빙은 같은 UI의 ETL 표시와 실행 영수증을 대조한다. 이 세 사례 수치를 더 넓은 데이터 범위 또는 검색 우위로 일반화하지 않는다.

### 최종 규모 스냅샷, 15:41 KST 개발 실측과 정본 대조

| 단계 | 실행 및 근거 | 관측 결과 |
| --- | --- | --- |
| 원문 수집 | 개발 루트에서 `.venv/bin/python -B data/filing-recipe/hydrate.py --output .scratch/dart-filings` 실행. [공개 원문 URL 및 지문 레시피](../../autorag-hackathon/data/filing-recipe/README.md) | DART 독립 원문 34건과 KIND 및 한국신용평가를 결합해 저장 문서 ID 36개, 동일 공시 중복 제거 시 독립 발행물 35건. 기준일 이후 대조 9건은 운영 검색 파티션과 교집합 0 |
| 추출 및 정규화 | `.venv/bin/python -B db/scripts/dev03_evidence.py rebuild --fetch --filings .scratch/dart-filings/as_of/document-inputs.jsonl`. [서식, 정규화 및 파일 명세](../../autorag-hackathon/data/README-dev03-etl.md) | 영속 DuckDB 6테이블에서 원천 88행, 문서 36행, 발췌 180행, 개체 176행, 사건 43행, 관계 176행 |
| 실제 적재 및 재실행 | 동일 입력으로 같은 `rebuild` 재실행. 제품 스냅샷 `3e82bb99f9cb3b5a57f3591c446d08801bca58638f09e1532559c5180ab0cbac`. [개발 실측 JSON](../../autorag-hackathon/docs/evidence/graph-etl-verification.json) | Neo4j 523노드, 176관계. 의미 관계 18개, 출처 관계 158개. 재실행 신규 DuckDB 행, Neo4j 노드 및 관계 모두 0 |
| 기준일과 원문 역추적 | 실제 Neo4j 간선을 DuckDB와 결합해 양 끝, 관계 타입, 공개일, 원본 SHA-256 및 문자 구간 대조. [공개일과 부정 대조 결과](../../autorag-hackathon/docs/graph-etl-results.md) | 176관계와 공개일 근거 36개를 대조. 세 시연의 카드 인용 21/21 대조는 사용자 인계 기준이다. 별도 감사 namespace의 원천 해시 불일치 실험에서 HTTP 200, `inconsistent_lineage`, 카드 0, Qwen 미호출 확인 |
| 금융 공시 본문 반례 | 격리 사본의 DART `20230818000424` 표지에서 `최대주주`를 `해당 없음`으로 바꿨다. 공식 SHA로는 검증 실패하며 사본만 별도 SHA로 고정하고 재구축했다. [실측 JSON의 raw_mutation 및 wide_raw_mutation](../../autorag-hackathon/docs/evidence/graph-etl-verification.json) | 기본 재구축은 34노드와 8관계에서 33노드와 7관계로 바뀌었다. 전체 규모에서는 노드 523개 유지, 관계 176개에서 175개. `DART-20230818000424-COVER`의 `HAS_MAJOR_SHAREHOLDER` 한 간선만 제거됐고 기존 175개가 일치했으며 추가 간선은 0 |

제출관리는 개발 실측 JSON의 시간, 활성 스냅샷, 테이블 집계, 재실행 증가량 및 부정 대조를 읽기 전용으로 확인했다. 촬영의 입력과 실행 ID는 영상 인계에서 별도로 대조한다.

### 데이터팀 추가 인계, 빈 체크아웃 재현 15:53:47 KST

비공개 PR `3c97b563197213ed90942006b647dbbbbae2a68e`를 빈 디렉터리에 푼 뒤 기존 WSL 의존성 및 Neo4j를 사용했다. 아래는 데이터 인계에 포함된 실제 명령이며 `python_bin`은 기존 개발 프로젝트의 Python을 가리킨다. 첫 줄은 공식 원문과 지문을 재취득한다. 두 번째 명령이 원문 추출, DuckDB 정규화, Neo4j 적재를 수행하며 동일한 명령을 한 번 더 실행해 증가량을 측정했다. [원문 레시피](../../autorag-hackathon/data/filing-recipe/README.md), [격리 실행 옵션과 산출물](../../autorag-hackathon/data/README-dev03-etl.md), [취득 영수증](../../autorag-hackathon/.scratch/control/graph-etl-audit/private-checkout-3c97b56-hydrate.json), [첫 재구축](../../autorag-hackathon/.scratch/control/graph-etl-audit/private-checkout-3c97b56-rebuild.json), [동일 입력 재실행](../../autorag-hackathon/.scratch/control/graph-etl-audit/private-checkout-3c97b56-repeat.json)

```bash
"$python_bin" -B data/filing-recipe/hydrate.py --output .scratch/dart-filings
"$python_bin" -B db/scripts/dev03_evidence.py rebuild \
  --namespace private-recipe-3c97b56 --work-dir .scratch/isolated-etl \
  --fetch --filings .scratch/dart-filings/as_of/document-inputs.jsonl
```

중간의 별도 `--raw-dir .scratch/isolated-etl/raw` 시도는 캐시 파일명과 원천 등록 파일명이 달라 `FileNotFoundError`로 종료됐다. 아래 재실행 집계는 `--fetch`를 사용한 두 정상 실행에 해당한다. [소스팀 시도 및 재검증 기록](../../autorag-hackathon/.scratch/control/dev-01.md)

- **수집 입력.** [DART URL 및 해시 목록](../../autorag-hackathon/data/filing-recipe/source-catalog.jsonl)과 [기본 KIND, KIS, DART 원문 카탈로그](../../autorag-hackathon/data/dev03-sources.json)를 사용했다. 공식 색인 35건, 본문 취득 34건, 본문과 섹션 49개, 고유 본문 SHA-256 47개다. 본문이 없는 색인 1건을 제외했고 재현 적재에 기준일 이후 문서는 0건이었다.
- **추출, 정규화 및 적재.** 원본 SHA-256, 공개일, 근거 ID, 페이지와 정규화 문자 구간을 연결했다. 격리 재현 SHA `3e82bb99f9cb`는 운영 스냅샷과 일치했다. DuckDB 문서 36행 및 발췌 180행, Neo4j 523노드 및 176관계였다. 같은 입력을 두 번째로 실행했을 때 DuckDB 여섯 테이블 및 Neo4j의 신규 노드와 관계가 모두 0이었다.
- **기준일 대조.** 정본에서 영풍제지 기준일을 `2023-08-17`로 지정한 실행 `[private session reference omitted]`은 앞서 공개된 문서 8건을 유지하고 `DART-20230818000424`를 제외했다. 기본 세 사례는 자료 공개 전일 경로 0건, 당일 각각 1건을 확인했다. [기준일 검사와 원문 반례](../../autorag-hackathon/docs/graph-etl-results.md#제품-화면과-반례)
- **원문 역추적.** 신라젠 `2019-07-10`의 KIND 발행결정 §20은 `[6697, 7067)`, 태영건설 `2023-06-30`의 한국신용평가 PDF 2쪽은 `[89, 652)`, 영풍제지 `2023-08-31`의 DART 표지와 계약표는 각각 `[149, 198)` 및 `[0, 708)`로 연결됐다. 원문 URL, SHA-256, 공개일, 근거 ID는 [실측 JSON의 api_ui_runs](../../autorag-hackathon/docs/evidence/graph-etl-verification.json)에서 확인할 수 있다. 표지 문구를 바꾼 격리 대조에서 해당 간선만 제거된 기록도 연결돼 있다.
- **운영 스냅샷과 화면 원문 연결, 16:00:26 KST.** Windows Chrome에서 기업코드 `00141404`로 영풍제지 `2023-08-31`을 선택해 공시 공개 시간선에서 세 번째 근거 카드로 이동하고 DART 원문을 새 탭에서 열었다. 첫 분석 `[private session reference omitted]`과 같은 기준일 후속 질문 `[private session reference omitted]`에서 모두 `3e82bb99f9cb`, 후보 공시 9개, OpenAI와 Qwen `verified`가 확인됐다. 첫 화면 그래프 4개를 기록했다. 이 결과는 브라우저 기능 검사 증거다. [실측 JSON의 interactive_demo_flow](../../autorag-hackathon/docs/evidence/graph-etl-verification.json), [Windows Chrome 검사 영수증](../../autorag-hackathon/.scratch/control/graph-etl-audit/demo-flow.json)

이 증거는 개발팀의 재현 실행을 제출관리에서 읽기 전용으로 대조한 결과다. 영상 제작과 공개는 최신 보류 지시를 적용한다.

### 단일 CLI 격리 재구축, 16:13:17 KST

개발팀은 ETL 코드, SQL과 Cypher, 원천 레지스트리만 새 디렉터리에 복사하고 `db/scripts/dev03_evidence.py rebuild --fetch --public-filings`로 원문 재취득부터 경로 조회까지 실행했다. 기존 원문 캐시와 DB, `data/manifest.jsonl`, `data/web-evidence.json`이 없는 입력이었다. [실행 예시](../../autorag-hackathon/README.md), [단일 CLI 실측](../../autorag-hackathon/docs/graph-etl-results.md#단일-cli의-격리-재구축), [격리 재구축 영수증](../../autorag-hackathon/docs/evidence/isolated-graph-rebuild.json)

| 검증 대상 | 격리 실측 |
| --- | --- |
| 빈 DB 적재 및 재실행 | 운영과 같은 정본 `3e82bb99f9cb`, Neo4j 523노드와 176관계. 첫 실행 전에 Neo4j와 DuckDB 모두 0, 재실행 신규 행, 노드와 관계 모두 0 |
| 기준일 및 원문 역추적 | 신라젠 2019-07-10, 태영건설 2023-06-30, 영풍제지 2023-08-31 각각 요청당 한도인 4경로. 신라젠 첫 공시 전날인 2019-03-18에 0경로. 원본 SHA-256 88개, 정규화 구간 180개, 문서 공개일 근거 36개 및 Neo4j 관계 176개를 대조 |
| 원문 변형 방어 | DART 사본의 최대주주 문구를 바꾸고 공식 SHA를 적용하면 종료 코드 1, staging DB 미생성. 사본 전용 지문으로 감사 재구축하면 523노드 유지, 176관계에서 175관계가 됨. 최대주주 관계 한 건만 제거 |

서식별 추출 규칙으로 확인한 결과의 범위는 위 자료다. 이전 영상 보류 뒤 사용자 지시에 따라 인물 광고 도입과 실제 제품 시연을 154.4초 영상으로 재편집했습니다.

## 4. 심사 증거와 최종 검증

| 공식 배점 | 증거 | 현재 상태 |
| --- | --- | --- |
| 문제 정의와 실용성 40 | PRD와 한 줄 소개, 개인투자자에게 공개 자료의 위험 맥락과 원문 위치를 제공 | 초안 |
| 완성도와 시연 40 | 실제 요청에서 기업, 기준일, 근거, 관계 탐색, 원문 링크. 최종 영상 및 원문부터 그래프까지의 재현 | 원문 ETL 재현 근거와 기존 촬영 자료를 보존했다. 공개 최종 MP4 및 실제 접근 일치 |
| 기술 설계 설명 20 | 공개 README에서 데이터와 검색, 관계, 공개 시점 검증 및 실행 방법을 설명 | 개발 문서 및 일부 실측 확보. 제출 SHA 대조 대기 |
| Qwen API +10 | 행사 제공 API 실제 서비스 호출 장면. README 및 폼에 실제 모델과 용도 | 영풍제지 본 촬영에서 `qwen3.7-plus`, HTTP 200, 14,157ms, `verified`. 현재 영상의 구간과 폼 문안을 대조했습니다. [폼, README 및 영상 연결](FORM_DRAFT.md#readme-및-영상-증거-교차-확인) |
| AutoRAG Agent +10 | 실제 서비스 런타임 호출 장면과 반환 근거 | 같은 실행에서 `minsync-bm25`, 검색 3,221ms 및 원문 근거 8개, 검증 답변 인용과 일치. 현재 영상의 구간과 폼 문안을 대조했습니다. [폼, README 및 영상 연결](FORM_DRAFT.md#readme-및-영상-증거-교차-확인) |

120점은 공식 최대 배점이며 팀 점수를 예단하지 않는다. 최종 승인 전에 사용자 폼, 공개 저장소, 최종 영상의 비로그인 재생, 결정 및 실행 근거를 대조한다. PPTX 2번, 4번, 7~11번, 참가자 본선 안내 및 Google Form 도움말을 사용했다.
