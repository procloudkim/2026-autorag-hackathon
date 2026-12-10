# RiskGraph 제출 폼 단일 답안 초안

**제출 상태: 준비 중.** 사용자가 본인 계정으로 이메일 기록에 동의하고 공식 폼을 직접 제출한다. 사용자 접수 확인 전까지 상태를 준비 중으로 유지한다.

**공식 제목** 「AutoRAG 해커톤 결과물 제출: 자유 아이디어 트랙」. 12월 10일 **17:40 KST 마감**, 팀당 대표자 1회 제출이다. 필수 7개는 아래 답안 6문항과 이메일 기록 체크 1개다. 공식 폼은 사용자만 입력하고 제출한다. [공식 제출 폼]([private link omitted])

**필수 이메일 기록 체크** 최종 접수 시 본인 계정 이메일 기록 동의 확인. Windows의 로그인된 폼에서 체크는 해제였다.

**Windows 실측** 개인 선택이 표시됐고, 나머지 필수 답안 입력란은 비어 있었다. 제출 폼 자체의 익명 접근은 미검증이다.

## 1. 팀 또는 개인 선택

**입력값** 개인. Windows 로그인 상태에서 개인이 선택된 것을 확인했다.

## 2. 프로젝트 한 줄 소개

**복사할 한 문장**

> RiskGraph는 개인투자자가 신라젠, 태영건설, 영풍제지의 투자 위험을 분석 기준일까지 공개된 공시와 보고서의 원문 근거와 관계 경로로 확인하는 서비스입니다.

위 문안은 세 사례에서 확인된 조회 범위에 맞춘다. 원문 기반 ETL, 분석 기준일 및 관계 경로의 실측은 [제출 증거표](SUBMISSION_CHECKLIST.md#3-데이터-및-etl-제출-증거표)에 정리했다. 제출 SHA에서 세 사례와 기능 범위를 한 번 더 대조한다.

## 3. GitHub 저장소 링크 (마감 시점 공개 저장소)

**복사할 지정 주소**

```text
https://github.com/procloudkim/2026-autorag-hackathon
```

개발 기준선은 `3613540`이다. 15:42 KST의 원격 `main` 관측 HEAD는 `47c222e9232a25355287d9447745a5418bc7f04f`다. 제출용 SHA는 발행 담당 확정과 재검증을 기다린다.

**상태** 15:42 KST 조회에서 GitHub 가시성 `PRIVATE`, 비로그인 링크 요청은 HTTP `404`였다. 원격 `main` README에서 실행 방법과 AutoRAG 설명을 확인했고, 정확한 모델 ID 및 용도 보완을 발행 담당에 인계했다. 공개가 별도로 승인되면 로그아웃 브라우저에서 해당 저장소, 제출 SHA의 파일 목록과 README를 실제로 열어 확인한다.

README에는 다음 네 항목을 기록하고 제출할 빌드와 맞춘다.

1. 해결할 문제와 대상 사용자
2. 실제 사용 모델과 각각의 용도
3. 준비 명령과 실행 방법
4. AutoRAG Agent의 실제 서비스 호출 위치

## 4. 사용 모델과 용도

**복사할 모델 문안**

```text
qwen3.7-plus: 행사 제공 Qwen API로 검색된 원문 근거에 기반한 답변 생성
gpt-6-luna: 서비스에서 검색된 공개 공시의 인용 후보 선택 및 원문 근거 추출
qwen3-tts-flash: 한국어 데모 영상 내레이션 합성, Serena 음성(영상 제작용)
```

영풍제지 제품 화면의 [촬영 실행 영수증](video/final-main-receipt.json) `[private session reference omitted]`에서 `gpt-6-luna`와 `qwen3.7-plus` 각각의 HTTP 200과 `verified`를 확인했다. TTS 합성은 영상 제작 근거이며 서비스 Qwen 가산점은 행사 제공 생성 API 실호출에 연결한다. 개발용 Codex 및 CPU 임베딩 스모크는 서비스 모델 입력값에서 제외한다.

## 5. AutoRAG Agent 사용 위치 (가산점 확인용, 사용하지 않았다면 '없음')

**복사할 AutoRAG Agent 사용 위치**

> FastAPI `POST /analyze` 요청의 근거 검색 단계에서 서비스가 AutoRAG Agent의 `autorag lite retrieve`를 실행합니다. 검색 방식은 `minsync-bm25`이며, 반환된 원문 근거를 기준일에 맞춰 선별해 Neo4j 관계 경로, 근거 카드 및 검증된 답변 인용에 연결합니다.

정본 ETL에서 촬영한 영풍제지 요청의 영수증에는 `minsync-bm25`, 검색 3,221ms와 반환 원문 근거 8개가 있다. Qwen이 표시한 `DART-20230818000424-COVER`는 같은 검색의 반환 근거다. 공시의 주식담보계약 존재와 실행 여부는 구별해 표현한다.

## 6. 데모 영상 링크 (3분 이하, 바로 재생 가능)

**확정 영상.** [RiskGraph-IF-I-HAD-KNOWN-175s.mp4](video/RiskGraph-IF-I-HAD-KNOWN-175s.mp4), 175.000초, 1920×1080, 30fps, 5,299,595 bytes. SHA-256 `f696df74bba20bb46934671b8c26a7f809f305db87378bffbb1208b5c3978b01`. Windows가 전체 디코딩, 표본 프레임과 실제 제품 실행 영수증 2개를 검증했다. [제작 및 QA 기록](video/PRODUCTION.md)

**복사할 제출 URL은 Pages 익명 재생 확인 대기.** Windows 담당이 공개 여부를 판단한다. Pages 공개 뒤 비로그인 상태에서 즉시 재생되고 175초 전체가 재생된 주소만 이 항목에 추가한다. 사용자가 이메일에 동의하고 공식 폼을 직접 전송한다.

## README 및 영상 증거 교차 확인

| 심사 항목 | README 및 폼 | 정본 ETL 영풍제지 촬영의 편집 구간 | 같은 실행의 증거 |
| --- | --- | --- | --- |
| AutoRAG Agent +10 | README의 사용 위치, 폼 5 및 6 | **01:20~01:40**, 서비스 검색과 반환 원문 | `minsync-bm25`, 3,221ms, 반환 원문 근거 8개. 검증 답변의 DART 표지 근거가 같은 검색에서 반환됐음 |
| Qwen API +10 | README의 실제 사용 모델과 용도, 폼 4 및 6 | **01:40~02:00**, 01:40 원문 선택, 01:45 Qwen 요청, 01:52 검증된 인용 | `gpt-6-luna` 4,701ms와 행사 `qwen3.7-plus` 14,157ms, 양쪽 HTTP 200 및 `verified`. Qwen 인용 `DART-20230818000424-COVER` |

두 가산점의 근거는 [같은 제품 실행 영수증](video/final-main-receipt.json) `[private session reference omitted]`에 연결된다. 02:15~02:35의 원문과 후속 질문은 [별도 실행 영수증](video/final-followup-receipt.json) `[private session reference omitted]`에 연결한다. 배점은 주최 측 기준이며 최종 제출 SHA의 README, 외부 재생 링크와 심사 판정은 대기다.

공식 제출 폼은 사용자가 직접 제출합니다. 개발자와 기록 동기화 도구는 로컬 초안 및 증거를 준비합니다.
