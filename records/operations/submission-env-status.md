# RiskGraph 제출 상태

**제출 상태는 준비 중이며 공식 접수 영수증은 미접수다.** 사용자 접수 확인 전까지 유지한다.

소스팀(RAG-오케, RAG-coder, RAG-codeer-2)은 사용자 지정 채팅 **해커톤제출관리**로 RiskGraph 저장소 URL, 제출용 프로젝트 설명, 시연 영상 URL을 전달한다. ENV-04는 아래 표에 인계값과 확인 시각(KST), 확인 근거를 기록한다. 사용자가 본인 계정 이메일 기록 동의와 폼 전송을 직접 수행한다. 접수 확인과 확인 가능한 제출 시각을 사용자가 알려주면 상태를 갱신한다.

| 항목 | 인계값, 검증 근거 | 확인 기준 | 상태 |
| --- | --- | --- | --- |
| 공개 저장소 링크 | 16:06 KST 비로그인 HTTP 200, `public`, README 확인. [공개 저장소](https://github.com/procloudkim/2026-autorag-hackathon) | 공개 소스 기준 커밋 `ea297fc567ab8e62b1a9b92020e7d21bf29aa2cd`와 실제 README를 대조 | 공개 확인 |
| 프로젝트 설명 | [복사용 문안](../../2026-12-10/FORM_DRAFT.md#2-프로젝트-한-줄-소개) 준비 | 제출용 설명이 실제로 있으며, RiskGraph 이름과 문제, 해결 방식이 드러나고 ChangeLens에서 공통으로 적용되는 기술, 평가 기준만 반영됐는지 확인 | 대기 |
| 시연 영상 | [공개 Pages](https://procloudkim.github.io/2026-autorag-hackathon/), [공개 최종 MP4](https://procloudkim.github.io/2026-autorag-hackathon/media/riskgraph-demo.mp4). 175초, 5,299,595 bytes, SHA-256 `f696df74bba20bb46934671b8c26a7f809f305db87378bffbb1208b5c3978b01` | 비로그인 200, 영상 Range 206, 전체 디코딩과 파일 일치. [답안 6번](../../2026-12-10/FORM_DRAFT.md#6-데모-영상-링크-3분-이하-바로-재생-가능)에 반영 | 공개 확인 |
| 17:40 KST 제출 | 사용자 직접 제출, 접수 확인 미수신 | 사용자의 RiskGraph 접수 확인 및 확인 가능한 제출 시각 기록 | 준비 중 |
