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

**공개 저장소.** README에 문제, 모델과 용도, 실행 방법, AutoRAG 검색 위치를 기록했습니다. [README](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/README.md)

## 4. 사용 모델과 용도

**복사할 모델 문안**

```text
qwen3.7-plus: 행사 제공 Qwen API로 검증된 금융 공시 근거를 인용하는 답변 생성
gpt-6-luna: AutoRAG가 찾은 공시에서 답변 근거가 될 원문 구간 선택
qwen3-tts-flash: 한국어 제출 영상 내레이션 합성, Serena 여성 음성 (영상 제작용)
```

제작 도구는 별도로 구분합니다. 광고의 인물과 연출 이미지는 ChatGPT 이미지 생성 기능, 한국어 내레이션은 행사 Qwen 음성 API의 여성 음성 Serena를 사용했어요. 제품의 두 모델은 같은 실제 영풍제지 요청에서 HTTP 200과 인용 검증 완료를 확인했습니다. [제품의 실제 모델 장면](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4?v=a406e17f8f6c#t=52.9,65.8)

## 5. AutoRAG Agent 사용 위치 (가산점 확인용, 사용하지 않았다면 '없음')

**복사할 AutoRAG 사용 위치**

> FastAPI `POST /analyze`의 공시 근거 검색에서 `LocalAnalysisPorts.search`가 AutoRAG Lite의 `autorag lite retrieve` 명령을 호출합니다. 검색 방식은 `minsync-bm25`이고 기준일 이내 근거를 Neo4j 관계와 Qwen 인용 카드에 연결합니다.

실제 촬영 실행은 공시 근거 8개를 반환했어요. 같은 실행에서 Qwen이 인용한 `DART-20230818000424-COVER`가 검색 결과에도 들어 있습니다. 공식 폼의 가산점은 주최 측에서 판단합니다. [서비스 검색 코드](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/src/riskgraph/adapters/analysis_runtime.py), [검색 화면](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4?v=a406e17f8f6c#t=47.8,52.9)

## 6. 데모 영상 링크 (3분 이하, 바로 재생 가능)

**복사할 데모 주소**

```text
https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c
```

영상은 154.4초, 1920×1080, 30fps입니다. 익명 페이지와 MP4 응답 HTTP 200, 바이트 범위 요청 HTTP 206을 확인했습니다. 공개 MP4는 19,477,268바이트이고 로컬 QA 파일과 SHA-256 `a406e17f8f6caadc7a13cedd096f9ae009f7a0bfb2d5881fb3f43baf477d0dc1`가 일치합니다. 새 Windows Edge 프로필에서 기본 음량에서 가청 오디오 신호와 영상의 마지막 프레임까지 확인했어요. [공개 플레이어](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c), [MP4 직접 재생](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4?v=a406e17f8f6c)

## README 및 영상 증거 교차 확인

| 항목 | 영상 구간 | 같은 요청의 실제 결과 |
| --- | --- | --- |
| 기업과 기준일, 위험 관계 | 00:22.1~00:37.5 | 영풍제지, 기준일 2023-08-31. 원문에서 확인되는 최대주주와 주식담보 경로, 조건을 확인합니다. |
| ETL과 그래프 | 00:41.6~00:47.8 | 공식 취득 문서를 DuckDB 스냅샷과 Neo4j 관계로 연결한 경로입니다. |
| AutoRAG Lite 검색 | 00:47.8~00:52.9 | `minsync-bm25`, 3,221ms, 반환 근거 8개 |
| OpenAI 원문 선택 | 00:52.9~00:56.7 | `gpt-6-luna`, HTTP 200, 4,701ms, 검증 근거 4개 |
| 행사 Qwen 응답 | 00:56.7~01:02.2 | `qwen3.7-plus`, HTTP 200, 14,157ms, `verified` |
| 인용과 공시 원문 | 01:02.2~01:12.6 | 답변 인용은 DART 표지의 발행회사와 최대주주 문장입니다. 공식 원표는 01:05.8부터 확인해요. |
| 후속 질문 | 01:12.6~01:19.4 | 같은 기업과 기준일에서 별도 요청으로 담보계약의 구체적 근거를 확인합니다. |
| WSL 사례 라이브러리와 스크리너 | 01:19.4~01:27.4 | WSL 리서치 작업공간에서 영풍제지 사례를 연 뒤 유사 활동 스크리닝 결과의 기업 행을 펼치고 8월 18일 공시 링크를 확인합니다. 촬영은 조회 GET 4회, POST 0회입니다. |
| 시스템 설명 | 01:34.4~02:34.4 | 사용자 지정 60초 설명 영상의 1,800프레임을 같은 순서로 붙이고 무음이던 원본에 동일한 Serena 내레이션을 추가했습니다. |

본 촬영 실행 ID는 `[private session reference omitted]`, 후속 촬영 실행 ID는 `[private session reference omitted]`입니다. 2023-08-18 공시 원표에는 담보 주식 합계 13,256,667주가 기재돼 있어요. [공식 DART 원표](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd)

공식 제출 폼은 사용자가 직접 제출합니다. 개발자와 기록 동기화 도구는 로컬 초안 및 증거를 준비합니다.
