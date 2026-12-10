**RiskGraph의 PRD v1.0을 정의하겠습니다.** 제품의 핵심은 주가 예측이나 종목 추천이 아니라, **개인투자자가 미처 발견하지 못한 투자 위험의 근거를 탐색하고, 서로 다른 정보 사이의 관계를 발견하는 것**입니다.

오늘 해커톤에서 실제 작동하는 MVP를 완성하면서, 향후 Knowledge Engineering·GraphRAG·AI Agent 개발 직무의 포트폴리오로 활용할 수 있도록 설계했습니다.

# RiskGraph — Product Requirements Document

**AI-powered Investment Risk Intelligence**

| 항목               | 명세                                           |
| ---------------- | -------------------------------------------- |
| Product          | RiskGraph                                    |
| Version          | PRD v1.0                                     |
| Date             | 2026-12-10                                   |
| Status           | MVP Definition                               |
| Target           | 개인투자자                                        |
| Environment      | WSL2 Local-first                             |
| Core Technology  | Qwen, AutoRAG, Neo4j, Python                 |
| Product Category | Financial Intelligence / GraphRAG / AI Agent |

---

# 1. Executive Summary

## 1.1 Problem

개인투자자는 방대한 공개정보에 접근할 수 있지만, 중요한 투자 위험의 근거를 발견하고 해석하며 서로 연결하는 데 어려움을 겪는다.

기업의 실질적인 위험은 단일 재무제표나 뉴스에 명시적으로 드러나지 않을 수 있다.

- 복잡한 공시 문서에 포함된 계약 조건
- 기업과 최대주주 사이의 재무적 이해관계
- 자회사 및 관계기업으로부터 전이되는 위험
- 과거 연구·임상시험 결과와 현재 사업의 연관성
- 조건부 채무 및 잠재적 자금조달 부담
- 공시의 정정 및 시간에 따른 정보의 변경

이러한 정보는 서로 다른 기관과 문서에 분산되어 있어 개인투자자가 종합적으로 분석하기 어렵다.

## 1.2 Solution

RiskGraph는 공개된 기업정보를 수집하고 구조화하여, 투자자가 미처 발견하지 못한 위험의 근거와 연결 관계를 탐색하는 AI Agent이다.

Qwen, AutoRAG, Temporal GraphRAG를 활용하여 기업의 직접적·간접적 위험 노출을 발견하고, 검증 가능한 원문 근거와 함께 제공한다.

## 1.3 Value Proposition

**전문투자자와 개인투자자 사이의 공개정보 탐색 및 해석 역량 격차를 줄인다.**

## 1.4 Product Vision

Make hidden risks visible, traceable, and understandable.

---

# 2. Problem Definition

## 2.1 Information Asymmetry

개인투자자와 전문투자자의 정보 분석 역량에는 차이가 존재한다.

| 영역             | 개인투자자의 문제                   |
| -------------- | --------------------------- |
| Discovery      | 무엇을 검색해야 하는지 알기 어렵다.        |
| Accessibility  | 필요한 정보가 여러 시스템에 분산되어 있다.    |
| Interpretation | 금융·계약·기술 전문용어를 해석하기 어렵다.    |
| Connection     | 서로 다른 사건과 개체의 관계를 발견하기 어렵다. |
| Verification   | 정보의 정확성과 출처를 검증하기 어렵다.      |
| Timeliness     | 변경된 정보와 기존 판단을 연결하기 어렵다.    |

## 2.2 Core Hypothesis

공개정보에 대한 의미 기반 검색과 관계 기반 탐색을 결합하면, 단순 기업명 검색보다 투자 판단에 필요한 근거를 더 효과적으로 발견할 수 있다.

해당 가설은 실제 사건 기반 비교 실험을 통해 검증한다.

## 2.3 Non-goals

RiskGraph는 다음 기능을 목적으로 하지 않는다.

- 주가 및 수익률 예측
- 매수·매도 종목 추천
- 자동 주식 거래
- 기업의 부실·범죄 여부 단정
- 비공개 정보 및 내부정보 탐지
- 투자 손실 방지 보장

---

# 3. Target User

## 3.1 Primary Persona

**개별 종목에 투자하거나 투자를 검토하는 개인투자자**

- 기업의 성장 가능성과 투자 위험을 동시에 파악하고자 한다.
- 공시와 재무제표를 확인하지만 전문적인 분석 역량에는 한계가 있다.
- 여러 기관의 정보를 반복적으로 검색하고 비교하기 어렵다.
- 뉴스와 시장의 평가에 의존하는 경우가 있다.
- AI가 제시한 정보의 원문 근거를 확인하고자 한다.

## 3.2 Jobs to Be Done

> 특정 기업에 투자하기 전에, 내가 아직 발견하지 못한 중요한 위험 요소와 그 근거를 파악하고 싶다.

> 새로운 공시가 발표되었을 때, 기존에 알고 있던 사실이나 판단이 어떻게 달라지는지 알고 싶다.

> 기업 자체에 문제가 없더라도 최대주주, 계열사, 주요 사업과 연결된 위험이 존재하는지 확인하고 싶다.

---

# 4. Historical Case Studies

## 4.1 Case 01 — 신라젠

**Risk Type: Conditional Obligation / Clinical Risk**

2019년 3월 19일 전환사채 발행 공시에는 펙사벡 임상 무용성 평가 결과에 따라 채권자의 만기보장수익률을 상향하는 조건이 포함되어 있었다.

### 분석 대상

- 기업 공시
- 전환사채 발행 조건
- 펙사벡의 과거 임상시험
- 원개발사 및 관련 연구
- 재무제표

### 발견해야 하는 관계

신라젠 → 펙사벡 → 임상시험 → 무용성 평가 → 전환사채 계약 조건 → 잠재적 재무 부담

### 핵심 사용자 질문

임상시험 결과가 부정적일 경우 연구개발 성과 외에 어떤 재무적 영향이 발생할 수 있는가?

### Benchmark Cutoff

2019-07-10

### Source

[KRX 전환사채 발행 공시 — 2019-03-19](https://kind.krx.co.kr/external/2019/03/19/000667/20190319002301/11324.htm)

## 4.2 Case 02 — 태영건설

**Risk Type: Contingent Liability / Liquidity Risk**

2023년 6월 한국신용평가 보고서에서는 태영건설의 PF 보증 규모와 미착공 사업장에 따른 잠재적인 상환 부담을 지적했다.

### 분석 대상

- 사업보고서 및 재무제표 주석
- PF 보증
- 시행사 및 사업장 정보
- 신용평가보고서
- 차입금 및 유동성
- 계열사 지원 가능성

### 발견해야 하는 관계

부동산 사업장 → 분양 및 착공 지연 → PF 상환 부담 → 보증기업 → 유동성 위험

### 핵심 사용자 질문

재무제표상 차입금 이외에 특정 조건에서 회사가 추가로 부담할 가능성이 있는 채무는 무엇인가?

### Benchmark Cutoff

2023-06-30

### Source

[한국신용평가 태영건설 평가보고서 — 2023-06-16](https://m.kisrating.com/fileDown.do?fileName=rs20230616-39.pdf\&gubun=2\&menuCd=R8)

## 4.3 Case 03 — 영풍제지·대양금속

**Risk Type: Collateral Exposure / Ownership Risk**

2023년 8월 대량보유상황보고서에는 최대주주의 주식담보 관련 계약이 공개되어 있었다.

### 분석 대상

- 최대주주 및 지분율
- 대량보유상황보고서
- 주식담보계약
- 투자주의 지정 이력
- 지분 변동 공시

### 발견해야 하는 관계

영풍제지 → 최대주주 → 주식담보대출 → 담보권 실행 가능성 → 지분 및 경영권 변동 가능성

### 핵심 사용자 질문

최대주주의 자금조달 구조가 해당 기업의 지분 및 경영권에 영향을 줄 수 있는가?

### Benchmark Cutoff

2023-08-31

### Source

[DART 대량보유상황보고서 — 2023-08-18, 접수번호 20230818000424](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230818000424)

※ 해당 공시는 재게시본을 통해 내용이 확인되었으며, 원본 문서 수집 및 대조가 필요하다.

## 4.4 Additional Cases

| 사례                  | 검증 목적                 |
| ------------------- | --------------------- |
| 아시아나항공·금호산업         | 정정 공시 및 계열사 위험 전이     |
| Silicon Valley Bank | 자산·부채 구조 및 거시경제 위험    |
| 유한양행                | 긍정적 사업 성과와 조건부 위험의 균형 |
| 별도 미사용 기업군          | 일반화 성능 및 오탐 검증        |

실패 사례만으로 투자 위험 예측 성능을 판단하지 않는다.

---

# 5. Risk Taxonomy

| ID  | Risk Pattern           | 정의                           |
| --- | ---------------------- | ---------------------------- |
| R01 | Financial Distress     | 유동성, 부채 및 자금조달 위험            |
| R02 | Conditional Obligation | 특정 사건에 따라 발생하거나 변경되는 지급 의무   |
| R03 | Contingent Liability   | 보증 및 약정에 따른 잠재적 채무           |
| R04 | Collateral Exposure    | 담보가치 변화에 따른 재무 및 지분 위험       |
| R05 | Ownership Risk         | 최대주주 및 지배구조 관련 위험            |
| R06 | Risk Contagion         | 연결된 기업으로부터 전이될 수 있는 위험       |
| R07 | Regulatory Risk        | 제재 및 규제 관련 위험                |
| R08 | Operational Dependency | 특정 기술·제품·사업에 대한 의존성          |
| R09 | Information Revision   | 정정 및 정보 변경에 따른 기존 판단의 변화     |
| R10 | Conditional Revenue    | 계약상 조건 충족 여부에 따른 미래 수익의 불확실성 |

MVP에서는 R02, R03, R04, R05, R08을 우선 구현한다.

위험 유형의 발견은 실제 손실이나 사건 발생을 확정적으로 의미하지 않는다.

---

# 6. User Journey

1. 사용자가 기업명 또는 종목코드를 입력한다.
2. 분석 기준일과 자연어 질문을 설정한다.
3. RiskGraph가 해당 기업의 주요 사업 및 연결 개체를 식별한다.
4. AutoRAG가 기업 공시와 관련 외부 문서에서 근거를 검색한다.
5. Neo4j가 직접적·간접적 관계를 탐색한다.
6. Qwen이 검색된 근거를 종합하고 위험 발생 조건을 설명한다.
7. 사용자가 위험 분석 결과, 연결 경로 및 원문 출처를 확인한다.
8. 사용자가 결과의 오류를 신고하거나 추가 검토 사항을 기록한다.
9. 검증된 수정 사항과 분석 이력이 Context Graph에 저장된다.

---

# 7. Functional Requirements

| ID    | Feature             | Requirement              | Priority |
| ----- | ------------------- | ------------------------ | -------- |
| FR-01 | Company Search      | 기업명·종목코드 기반 기업 식별        | P0       |
| FR-02 | Temporal Query      | 분석 기준일 이전 공개정보만 검색       | P0       |
| FR-03 | Risk Discovery      | 자연어 질의 기반 위험 근거 탐색       | P0       |
| FR-04 | Hybrid Retrieval    | 키워드·벡터·그래프 검색 결합         | P0       |
| FR-05 | Multi-hop Retrieval | 관련 기업·계약·사업·사건의 간접 관계 탐색 | P0       |
| FR-06 | Evidence Citation   | 분석 결과에 원문과 출처 연결         | P0       |
| FR-07 | Risk Explanation    | 위험 발생 조건과 잠재적 영향 설명      | P0       |
| FR-08 | Graph Visualization | 발견된 개체 및 관계 시각화          | P0       |
| FR-09 | Counter Evidence    | 위험을 완화하거나 반박하는 근거 제공     | P0       |
| FR-10 | Data Coverage       | 데이터 확보 범위 및 누락 정보 표시     | P0       |
| FR-11 | Context Memory      | 과거 분석 결과 및 근거 저장         | P1       |
| FR-12 | Human Feedback      | 사용자 피드백 및 수정 이력 저장       | P1       |
| FR-13 | Change Detection    | 신규·정정 공시의 변경 영향 분석       | P1       |
| FR-14 | Risk Monitoring     | 관심 기업의 지속적인 위험 변화 추적     | P2       |

---

# 8. Product Output

분석 결과는 위험 항목별 Evidence Card로 제공한다.

## 8.1 Required Fields

- Risk title
- Risk category
- Target company
- Related entities
- Observed facts
- Risk trigger
- Potential impact
- Relationship path
- Supporting evidence
- Counter evidence
- Publication date
- Source URL
- Verification status
- Missing information
- Analysis cutoff date

## 8.2 Example

기업: 신라젠

분석 기준일: 2019-07-10

위험 유형: 조건부 자금조달 부담

확인된 사실: 1,100억 원 규모의 전환사채 발행 조건에 임상 무용성 평가 결과와 연동되는 수익률 조정 조항이 존재한다.

위험 발생 조건: 부정적인 평가 결과 또는 계약상 정해진 기한까지 평가 결과가 통지되지 않는 경우.

잠재적 영향: 해당 계약 조건에 따른 채권 상환 부담이 증가할 수 있다.

관계 경로: 기업 → 후보물질 → 임상 평가 → 계약 조항 → 금융 의무

불확실성: 기준일 현재 임상시험의 최종 결과와 실제 상환 부담은 확정할 수 없다.

추가 검토: 현금성 자산, 미상환 사채 잔액, 추가 자금조달 가능성.

원문 근거: 2019-03-19 전환사채권 발행결정 제20항.

## 8.3 Output Principles

- 확인된 사실과 AI의 추론을 구분한다.
- 단정적인 투자 위험 점수나 파산 확률을 제공하지 않는다.
- 근거가 없으면 판단을 유보한다.
- 긍정적 근거와 부정적 근거를 함께 제공한다.
- 관계가 존재한다는 이유만으로 위험의 실제 전이를 확정하지 않는다.

---

# 9. Data Requirements

## 9.1 Data Sources

| Source             | Data                | Priority |
| ------------------ | ------------------- | -------- |
| Open DART          | 공시 원문, 재무제표, 기업 식별자 | P0       |
| KRX KIND           | 거래소 공시, 투자주의, 지분 변동 | P0       |
| 한국신용평가             | 신용등급, PF 및 유동성 분석   | P0       |
| ClinicalTrials.gov | 임상시험 등록 및 변경 이력     | P0       |
| PubMed             | 임상시험 결과 및 관련 연구     | P0       |
| 금융위원회              | 행정처분 및 공시 위반        | P1       |
| 공정거래위원회            | 기업집단 및 계열사          | P1       |
| SEC EDGAR          | 해외 기업 공시            | P2       |
| GDELT              | 글로벌 기업 뉴스 및 사건      | P2       |
| GLEIF              | 글로벌 법인 및 모기업 식별     | P2       |

## 9.2 Data Architecture

Raw Layer:

- 원본 XML, HTML, JSON, PDF
- 원본 URL 및 수집 시점
- 파일 해시
- 문서 버전

Processed Layer:

- 정제된 문서 및 청크
- 기업 식별자
- 추출된 개체와 관계
- 재무 및 계약 정보
- 공개 시점과 유효 시점

Serving Layer:

- AutoRAG 문서 인덱스
- Neo4j Knowledge / Context Graph
- DuckDB 정형 데이터 저장 및 조회

## 9.3 Data Scale

MVP 목표:

- 핵심 사례 3개 기업군
- 최소 3종의 이기종 데이터 소스
- 실제 원문 중심의 초기 문서 30\~60건 확보 목표
- 평가용 관련 문서와 무관 문서 포함

장기 확장 목표:

- 국내외 상장기업 전체
- 수십 년간의 공시 및 기업 사건
- 1억 건 이상의 공개 원천 레코드에 접근 가능한 데이터 파이프라인

원천 데이터 규모, 실제 수집량, 인덱싱량, 그래프 저장량을 구분하여 보고한다.

---

# 10. Knowledge Graph & Ontology

## 10.1 Core Entities

| Entity              | Description       |
| ------------------- | ----------------- |
| Company             | 기업                |
| Person              | 공개 문서에서 확인된 관련 인물 |
| Shareholding        | 지분 보유             |
| FinancialInstrument | CB, BW, 채권 등 금융상품 |
| Contract            | 계약 및 약정           |
| Clause              | 개별 계약 조항          |
| Asset               | 사업상 주요 자산 및 후보물질  |
| Project             | 사업장, 연구개발 및 임상시험  |
| Event               | 기업 및 외부 사건        |
| Risk                | 위험 노출 또는 시나리오     |
| Document            | 원천 문서             |
| Evidence            | 검증 가능한 근거         |
| Assessment          | AI 분석 결과          |
| Feedback            | 검토 및 수정 이력        |

## 10.2 Core Relationships

| Relationship    | 의미               |
| --------------- | ---------------- |
| OWNS            | 지분 또는 자산 보유      |
| CONTROLS        | 지배 관계            |
| INVESTS_IN      | 투자 관계            |
| ISSUES          | 금융상품 발행          |
| GUARANTEES      | 채무 보증            |
| COLLATERALIZES  | 담보 제공            |
| DEVELOPS        | 기술 및 제품 개발       |
| CONTAINS        | 문서 또는 계약의 구성 관계  |
| DEPENDS_ON      | 특정 사업·조건에 대한 의존성 |
| TRIGGERS        | 계약상 발생 조건        |
| EXPOSES_TO      | 잠재적 위험 노출        |
| SUPPORTED_BY    | 원문 근거 연결         |
| CONTRADICTED_BY | 반박 근거 연결         |
| SUPERSEDES      | 정정 및 이전 정보 대체    |

## 10.3 Temporal Model

모든 중요한 사실과 관계에 다음 메타데이터를 부여한다.

- published_at: 정보가 공개된 시점
- valid_from: 사실 또는 관계의 유효 시작 시점
- valid_to: 유효 종료 시점
- observed_at: 시스템이 정보를 수집한 시점
- source_id: 원천 문서 식별자
- verification_status: 검증 상태

공개 시점과 실제 사건 발생 시점을 혼동하지 않는다.

과거 시점 분석 시 기준일 이후 공개된 문서 및 관계를 사용할 수 없다.

## 10.4 Provenance

그래프의 모든 주요 관계는 원문 문서 또는 검증된 데이터에 연결되어야 한다.

LLM이 추출한 미검증 관계는 확인된 사실과 분리한다.

---

# 11. Context Graph & Agent Memory

## 11.1 Objective

과거 분석 결과가 어떤 근거와 시점에 의존했는지 추적하고 새로운 정보가 나타났을 때 기존 판단을 재검토한다.

## 11.2 Memory Types

| Memory          | 내용                 |
| --------------- | ------------------ |
| Semantic Memory | 검증된 기업 및 관계 지식     |
| Episodic Memory | 과거 질의와 분석 결과       |
| Decision Memory | 사용자가 기록한 검토 판단과 이유 |
| Feedback Memory | 사용자 수정 및 검증 이력     |

## 11.3 Memory Lifecycle

1. 분석 결과 생성
2. 근거 및 분석 기준일 저장
3. 사용자 피드백 수집
4. 오류 또는 변경 근거 검증
5. 기존 분석 결과 버전 보존
6. 검증된 정보 갱신
7. 이후 분석에 반영

사용자 의견은 검증 없이 사실 그래프에 반영하지 않는다.

---

# 12. Technical Architecture

## 12.1 Technology Stack

| Layer           | Technology                  |
| --------------- | --------------------------- |
| LLM             | Qwen API                    |
| Retrieval       | AutoRAG 2.0                 |
| Embedding       | Qwen3-Embedding-0.6B        |
| Indexing        | MinSync                     |
| Graph Database  | Neo4j Community             |
| Graph Query     | Cypher                      |
| Data Pipeline   | Python, Polars, httpx       |
| Data Storage    | Parquet, DuckDB             |
| Backend         | FastAPI, Pydantic           |
| Integration     | MCP 또는 AutoRAG CLI          |
| Frontend        | Streamlit                   |
| Visualization   | Pyvis                       |
| Evaluation      | pytest, Custom Evaluator    |
| Runtime         | WSL2 Ubuntu 24.04           |
| Environment     | uv, Node.js, Docker Compose |
| Version Control | GitHub                      |

## 12.2 Component Responsibilities

**AutoRAG**

- 비정형 원문 검색
- 의미 기반 근거 탐색
- Hybrid Retrieval
- 관련 근거 반환

**Neo4j**

- 개체 및 관계 저장
- 다단계 관계 탐색
- 시간적 지식 관리
- Context Graph 및 Provenance

**Qwen**

- 자연어 질의 이해 및 분해
- Entity / Relationship Extraction
- 위험 유형 분류
- 검색 근거의 의미 해석
- 조건부 위험 설명
- 최종 응답 생성

**DuckDB**

- 재무 수치 조회 및 계산
- 기업 식별자 매핑
- 날짜 기반 데이터 필터링
- 평가 데이터 집계

## 12.3 Processing Workflow

Ingestion → Parsing → Entity Extraction → Entity Resolution → Schema Validation → Indexing & Graph Construction → Query Planning → Temporal Filtering → Hybrid & Multi-hop Retrieval → Evidence Fusion → Qwen Reasoning → Output Validation → User Interface → Feedback

## 12.4 Architecture Constraints

- 클라우드 인프라를 사용하지 않는다.
- WSL2에서 로컬 서비스 및 데이터베이스를 실행한다.
- Qwen API와 공개 데이터 수집에 외부 네트워크를 사용한다.
- Neo4j에 Knowledge Graph와 Context Graph를 함께 구현한다.
- 별도 벡터 DB와 추가 Agent Framework는 필수 구성에서 제외한다.
- 모든 수치 계산 및 시점 검증은 코드로 수행한다.

---

# 13. Evaluation Framework

## 13.1 Research Question

AutoRAG와 Temporal Knowledge Graph를 결합하면 일반적인 검색 및 Vector RAG 대비 투자 위험 근거 발견 성능을 개선할 수 있는가?

## 13.2 Experimental Design

| System | Configuration                    |
| ------ | -------------------------------- |
| B0     | Keyword Search                   |
| B1     | Naive Vector RAG                 |
| B2     | AutoRAG Hybrid Retrieval         |
| E1     | AutoRAG + Neo4j GraphRAG         |
| E2     | AutoRAG + Temporal Context Graph |

동일한 문서 집합, 분석 기준일, 생성 모델, 질문 및 검색 예산을 사용하여 비교한다.

## 13.3 Golden Dataset

초기 평가 질의 30개를 목표로 한다.

- 핵심 사례 기반 질의: 18개
- 위험 완화·반박·대조군 질의: 6개
- 미래 정보 누출 및 근거 부족 검증 질의: 6개

정답에는 기대하는 근거 ID, 관계 경로, 수치, 공개 시점 및 허용 가능한 결론을 기록한다.

## 13.4 Success Metrics

| Metric                             | MVP Target       |
| ---------------------------------- | ---------------- |
| Evidence Recall\@10                | ≥ 80%            |
| Evidence Precision\@10             | ≥ 70%            |
| Relationship Accuracy              | ≥ 85%            |
| Multi-hop Accuracy                 | ≥ 80%            |
| Citation Accuracy                  | ≥ 95%            |
| Future Information Leakage         | 0건               |
| Unsupported Material Claims        | 0건               |
| Risk vs. Counter Evidence Coverage | 양측 근거 존재 시 모두 제시 |
| P95 Query Latency                  | ≤ 60초 목표         |
| Cost per Query                     | 실측 및 보고          |

위 수치는 검증 전 목표치이며 실제 달성 성능이 아니다.

Baseline 대비 개선되지 않은 결과도 공개한다.

## 13.5 Evaluation Integrity

- 분석 기준일 이후 문서와 관계를 검색 대상에서 제외한다.
- 사후 사건과 판결 정보는 평가 정답 영역에 별도 격리한다.
- LLM의 사전학습 지식에 따른 미래 정보 유출 여부를 검사한다.
- 근거 없이 생성한 사실은 실패 처리한다.
- 개발에 사용한 사례와 최종 일반화 평가 사례를 분리한다.
- 정상 기업과 위험이 완화된 사례를 포함한다.
- 문서 검색 성능과 실제 투자 결과 예측 성능을 구분한다.

---

# 14. Non-functional Requirements

| Category           | Requirement                |
| ------------------ | -------------------------- |
| Explainability     | 모든 주요 위험 주장에 검증 가능한 근거 제공  |
| Temporal Integrity | 미래 정보 참조 차단                |
| Reproducibility    | 동일 데이터와 설정에서 평가 재실행 가능     |
| Security           | API Key 환경변수 관리            |
| Reliability        | 검색 실패 및 근거 부족 시 명시적 오류 처리  |
| Data Quality       | 중복, 단위, 식별자, 날짜 검증         |
| Auditability       | 분석 결과와 근거의 버전 기록           |
| Maintainability    | 데이터 수집·검색·그래프·생성 모듈 분리     |
| Scalability        | 신규 기업 및 데이터 소스 추가 가능한 구조   |
| Privacy            | 불필요한 개인정보 및 비공개 투자정보 수집 금지 |

---

# 15. MVP Scope

## P0 — Hackathon MVP

- Qwen API 실제 호출
- AutoRAG 실제 검색
- 실제 공개 데이터 수집 및 파싱
- 신라젠·태영건설·영풍제지 사례 지원
- 기업·계약·사건 중심 Neo4j 지식그래프
- 최소 2-hop 이상의 관계 탐색
- 분석 기준일 필터링
- 근거 기반 Risk Card
- 그래프 시각화
- 최소 Baseline 비교 실험
- README 및 Demo

## P1 — Portfolio Enhancement

- 전체 Benchmark 및 Ablation Study
- Temporal Context Graph
- 분석 버전 관리
- Human-in-the-loop
- 사용자 피드백 기반 검색·출력 개선
- 정정 공시 변경 분석
- 미사용 기업군 일반화 검증

## P2 — Production Extension

- 국내외 기업 데이터 확대
- 대규모 인덱싱 및 부하 테스트
- 신규 공시 모니터링
- 관심 기업 알림
- 개인 투자 검토 기록 연동
- 선택적 클라우드 배포

---

# 16. Definition of Done

MVP는 다음 기준을 충족해야 완료된 것으로 간주한다.

- 세 개 핵심 사례가 동일한 서비스 인터페이스에서 분석된다.
- 위험 결과를 사전에 하드코딩하지 않는다.
- 서로 다른 데이터 소스의 근거를 검색한다.
- Neo4j를 통해 간접 관계를 실제 탐색한다.
- Qwen을 통해 근거 기반 응답을 생성한다.
- 모든 주요 사실의 출처를 확인할 수 있다.
- 분석 기준일 이후의 정보가 답변에 포함되지 않는다.
- 근거가 부족한 경우 판단을 유보한다.
- Baseline과 실험 결과가 기록된다.
- WSL2에서 재현 가능한 실행 방법이 문서화된다.

일부 기준을 달성하지 못한 경우 미구현 또는 검증 실패로 명시한다.

---

# 17. Deliverables

| Artifact           | Description     |
| ------------------ | --------------- |
| PRD.md             | 제품 요구사항         |
| ARCHITECTURE.md    | 시스템 아키텍처        |
| ONTOLOGY.md        | 개체 및 관계 정의      |
| DATA_MANIFEST.md   | 데이터 출처 및 규모     |
| EVALUATION.md      | 평가 방법과 실제 결과    |
| README.md          | 프로젝트 설명 및 실행 방법 |
| docker-compose.yml | 로컬 인프라          |
| pyproject.toml     | Python 의존성      |
| .env.example       | 환경변수 명세         |
| Source Code        | 실제 서비스 구현       |
| Demo Video         | 사용자 시나리오 기반 시연  |

---

# 18. Risks & Assumptions

| Risk           | Mitigation                  |
| -------------- | --------------------------- |
| 과거 공시 원본 확보 실패 | 공식 문서 우선, 재게시본은 별도 표시       |
| 기업 식별 오류       | 공식 식별자 기반 Entity Resolution |
| LLM 환각         | 출처 연결, 출력 검증 및 판단 유보        |
| 사후확신편향         | 기준일 기반 평가 및 대조군 확보          |
| 미래 정보 유출       | 사전·사후 데이터 물리적 분리            |
| 과도한 위험 판단      | 반대 근거 및 불확실성 제공             |
| API 호출 실패      | 재시도, 캐싱, 명시적 오류 처리          |
| 대규모 데이터 처리 한계  | 데이터 범위 제한 및 증분 처리           |
| 개발 시간 부족       | 핵심 E2E 워크플로 우선 구현           |
| 데이터 이용권한       | 공개 데이터의 이용약관 및 재배포 조건 확인    |

---

# 19. Product Positioning

RiskGraph는 주가를 예측하지 않는다.

RiskGraph는 투자자가 발견하지 못했던 중요한 사실과 관계를 탐색하고, 그 근거를 확인할 수 있도록 지원한다.

투자 결정을 대신 내리는 AI가 아니라, 투자자가 더 충분한 정보를 바탕으로 판단할 수 있도록 돕는 AI이다.

## **MVP 핵심 아키텍처**

## **핵심 서비스 UI 목업**

# **RiskGraph**

MVP Concept

Discover what you might have missed.

분석 대상 기업신라젠 (215600)

분석 기준일

2019-07-10

## **신라젠**

Point-in-Time Risk Analysis

검토 필요

발견된 위험 근거

**임상시험 연계 자금조달 부담**\
1,100억 원 규모 CB에 임상 평가 결과와 연동되는 수익률 조정 조건 존재

Risk Relationship Path

위험 발생 조건부정적 무용성 평가 또는 계약상 기한 내 결과 미통지

불확실성 및 완화 요인임상 평가 결과 및 실제 상환 부담은 기준일 현재 불확실

원천 데이터 확인

공시·보고서 원문

사례 선택이 가능한 정적 데이터 기반 UI 목업입니다. 실제 AI 검색 및 분석 결과는 아닙니다.

## **설계 판단 및 검증 사항**

이번 PRD에서 중요한 설계 결정은 다음과 같습니다.

| 의사결정                 | 이유                   |
| -------------------- | -------------------- |
| 국내 기업 3개 사례 우선       | 서로 다른 위험 패턴의 범용성 검증  |
| Temporal Graph 필수    | 사후 정보를 활용한 허위 성능 방지  |
| 근거 중심 Risk Card      | 일반 챗봇과 차별화           |
| 투자 위험 점수 제외          | 검증되지 않은 정량적 위험 판단 방지 |
| Context Graph 단계적 구현 | 당일 개발 복잡도 감소         |
| 클라우드 제외              | WSL2 중심 개발           |
| Ablation Study 수행    | 각 기술의 실질적인 기여도 입증    |

신라젠의 전환사채 조건과 태영건설의 PF 위험은 공식 원문에서 재확인했습니다. 영풍제지 관련 2023년 8월 공시는 재게시본으로 확인했으며 DART 원본 대조가 필요합니다.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://kind.krx.co.kr\&sz=32)

kind.krx.co.kr+2



현재 PRD의 성능 지표와 데이터 규모는 **설계 목표이지 실측 결과가 아닙니다.** 또한 AutoRAG·Qwen·Neo4j의 실제 로컬 연동 검증은 아직 수행하지 않았습니다.

**프로젝트의 가장 중요한 기술적 성과는 화려한 Agent를 만드는 것이 아니라, 일반적인 검색으로 놓쳤던 투자 위험의 근거를 GraphRAG가 실제로 얼마나 더 발견했는지 정량적으로 증명하는 것입니다.**