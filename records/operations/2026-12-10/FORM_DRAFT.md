# RiskGraph 제출 폼 복사용 최종 답안

**제출 상태는 준비 중이며 공식 접수 영수증은 미접수다.** 사용자가 본인 계정으로 이메일 기록에 동의하고 공식 폼을 직접 제출한다.

**공식 제목** 「AutoRAG 해커톤 결과물 제출: 자유 아이디어 트랙」. 12월 10일 **17:40 KST 마감**, 팀당 대표자 1회 제출이다. 필수 7개는 아래 답안 6문항과 이메일 기록 체크 1개다. 공식 폼은 사용자만 입력하고 제출한다. [공식 제출 폼]([private link omitted])

**필수 이메일 기록 체크** 최종 접수 시 본인 계정 이메일 기록 동의 확인. Windows의 로그인된 폼에서 체크는 해제였다.

**Windows 실측** 개인 선택이 표시됐고, 나머지 필수 답안 입력란은 비어 있었다. 제출 폼 자체의 익명 접근은 미검증이다.

## 1. 팀 또는 개인 선택

**입력값** 개인. Windows 로그인 상태에서 개인이 선택된 것을 확인했다.

## 2. 프로젝트 한 줄 소개

**복사할 한 문장**

> RiskGraph는 개인투자자가 신라젠, 태영건설, 영풍제지의 투자 위험을 분석 기준일까지 공개된 공시와 보고서의 원문 근거와 관계 경로로 확인하는 서비스입니다.

## 3. GitHub 저장소 링크 (마감 시점 공개 저장소)

**복사할 지정 주소**

```text
https://github.com/procloudkim/2026-autorag-hackathon
```

**공개 확인.** 16:06 KST 비로그인 HTTP 200과 `public` 상태를 확인했다. 데이터 파이프라인과 데모 배포에서 검증한 소스 커밋은 `ea297fc567ab8e62b1a9b92020e7d21bf29aa2cd`다. 공개 README에서 해결할 문제, 실제 모델과 용도, 실행 방법, AutoRAG 호출 흐름을 확인했다. [공개 README](https://github.com/procloudkim/2026-autorag-hackathon/blob/ea297fc567ab8e62b1a9b92020e7d21bf29aa2cd/README.md)

## 4. 사용 모델과 용도

**복사할 모델 문안**

```text
qwen3.7-plus: 행사 제공 Qwen API로 검증된 공시 근거에 기반한 답변 생성 및 원문 인용
gpt-6-luna: 검색된 공개 공시의 근거 구간 선택, 제품에서 원문과 대조해 인용 확정
qwen3-tts-flash: 한국어 데모 영상 내레이션 합성, Serena 음성(영상 제작용)
```

제품에서의 실제 사용은 촬영 실행 `[private session reference omitted]`에서 두 모델의 HTTP 200 및 원문 인용 검증 `verified`로 확인했다. 한국어 TTS는 영상 제작에 사용했다. [실제 모델 호출과 검증된 인용 장면](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4#t=100,120)

## 5. AutoRAG Agent 사용 위치 (가산점 확인용, 사용하지 않았다면 '없음')

**복사할 AutoRAG Agent 사용 위치**

> FastAPI `POST /analyze` 요청의 근거 검색 단계에서 `src/riskgraph/adapters/analysis_runtime.py`의 `search`가 AutoRAG Agent의 `autorag lite retrieve`를 호출합니다. 검색 방식은 `minsync-bm25`이며, 반환한 공시 원문을 기준일에 맞춰 선별해 Neo4j 관계 경로, 근거 카드 및 검증된 답변 인용에 연결합니다.

영풍제지 촬영 요청에서 검색 3,221ms 및 원문 근거 8개를 확인했다. Qwen이 인용한 `DART-20230818000424-COVER`는 같은 검색의 반환 근거다. [공개 AutoRAG 호출 코드](https://github.com/procloudkim/2026-autorag-hackathon/blob/ea297fc567ab8e62b1a9b92020e7d21bf29aa2cd/src/riskgraph/adapters/analysis_runtime.py#L95-L106), [실제 검색 장면](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4#t=80,100)

## 6. 데모 영상 링크 (3분 이하, 바로 재생 가능)

**복사할 데모 주소**

```text
https://procloudkim.github.io/2026-autorag-hackathon/
```

**실제 공개 최종본.** 175.000초, 1920×1080, 30fps, 5,299,595 bytes. 비로그인 페이지와 영상 모두 HTTP 200, MP4 Range 요청은 HTTP 206이었다. 새 비로그인 Edge 세션에서 175초 전체 재생을 확인했고, 공개 MP4 영상과 AAC 음성을 전체 디코딩했다. 공개 파일 SHA-256 `f696df74bba20bb46934671b8c26a7f809f305db87378bffbb1208b5c3978b01`은 로컬 검증본과 일치한다. [비로그인 데모 페이지](https://procloudkim.github.io/2026-autorag-hackathon/), [공개 최종 MP4](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4)

## README 및 영상 증거 교차 확인

| 확인 항목 | README 및 폼 | 확정 영상 구간 | 12월 10일 KST 호출 시작, 같은 실행의 결과 |
| --- | --- | --- | --- |
| AutoRAG Agent 가산점 근거 | README의 사용 위치, 폼 5 및 6 | **01:20~01:40**, 서비스 검색과 반환 원문 | **15:45:32.456**, `minsync-bm25`, 3,221ms, 원문 근거 8개 반환, `ok`. 답변의 DART 표지가 같은 검색에 포함됨 |
| OpenAI 원문 선택 | README의 모델과 용도, 폼 4 | **01:40~01:45**, 원문 선택 및 검증 | **15:45:35.877**, 요청과 응답 `gpt-6-luna`, HTTP 200, 4,701ms, `verified`. 표지와 담보계약표를 포함한 근거 4건을 원문 대조로 검증 |
| 행사 Qwen API 가산점 근거 | README의 실제 모델과 용도, 폼 4 및 6 | **01:45~01:52**, 모델 및 응답 상태. **01:52~02:00**, 검증된 인용 | **15:45:40.855**, 요청과 응답 `qwen3.7-plus`, HTTP 200, 14,157ms, `verified`. 인용 `DART-20230818000424-COVER` |

**촬영 질문** 영풍제지, 분석 기준일 2023-08-31, “최대주주의 주식담보계약 내용과 확인 가능한 지분 관계를 알려주세요.” 제품이 표시한 검증 인용에는 “발행회사명 영풍제지(주) 발행회사와의 관계 최대주주”가 들어 있다. 공시일은 2023-08-18이다. 정규화한 표지 원문의 문자 구간 `[149, 198)`과 담보계약표의 OpenAI 선택 구간 `[299, 389)`을 영수증에서 대조했다. [DART 표지 원문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=1&offset=786&length=5286&dtd=dart3.xsd), [DART 담보계약표 원문](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd)

표의 모든 값은 같은 본 촬영 실행 `[private session reference omitted]`에 속한다. 02:15~02:35 원문 및 후속 질문은 별도 실행 `[private session reference omitted]`다. 가산점은 주최 측이 판정한다. [공개 최종 영상의 후속 질문 장면](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4#t=135,155)

공식 제출 폼은 사용자가 직접 제출합니다. 개발자와 기록 동기화 도구는 로컬 초안 및 증거를 준비합니다.
