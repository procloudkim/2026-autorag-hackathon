# RiskGraph | 그날까지 공개된 공시로 위험을 설명할 수 있을까?

2026년 12월 10일 AutoRAG 해커톤 자유 아이디어 트랙에서 만든 개인투자자용 공시 리서치 도구입니다. 기업과 분석 기준일을 고르면 그날까지 공개된 계약과 재무 관계를 찾아, 사용자가 답변의 근거를 원문 표의 해당 행까지 따라갈 수 있어요.

[2분 34초 데모](https://procloudkim.github.io/2026-autorag-hackathon/?v=a406e17f8f6c) | [마감 전 소스](https://github.com/procloudkim/2026-autorag-hackathon/tree/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb) | [당일 작업 기록과 회고](2026-12-10.md)

## 같은 질문, 날짜에 따라 달라지는 답

영풍제지의 최대주주 대양금속은 주식을 얼마나 담보로 맡겼을까요? **2023년 8월 17일** 기준으로는 7월 6일 보고서의 계약 4건, 합계 **12,791,667주**가 답입니다. **8월 18일** 보고서에는 8월 10일에 맺은 다섯 번째 계약 **465,000주**가 더해져 합계가 **13,256,667주**로 바뀌어요. 해커톤 당일의 시스템은 7월 보고서를 관계로 읽지 못해 8월 17일에는 근거가 없다고 답했습니다. 마감 뒤 원문을 다시 대조하다 찾은 누락이고, 지금은 두 날짜를 평가 질문 한 쌍으로 고정해 두었어요. 두 표는 당시 담보 수량을 보여줍니다. 담보권의 실제 행사 여부를 판단하려면 후속 공시가 필요합니다. [7월 6일 계약표](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230706000443&dcmNo=9341309&eleId=15&offset=50778&length=12508&dtd=dart3.xsd) | [8월 18일 계약표](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd) | [평가 질문과 검색 실험](../benchmark/README.md) | [영상에 담긴 당시 비교](https://github.com/procloudkim/2026-autorag-hackathon/blob/8df01e85e6a2fd81f35ed2ebde2482cd50c1f03f/docs/evidence/campaign/edit.md)

## 내 역할과 선택

저는 제품 방향을 RiskGraph로 정하고, 개인투자자가 **당시 알 수 있었던 근거**를 직접 확인하는 것을 시연 기준으로 삼았습니다. 초기에 검토한 1억 건 검색 조건은 해제했어요. 한정된 시간에는 신라젠의 전환사채, 태영건설의 PF 보증, 영풍제지의 주식담보계약을 각각 원문까지 재현할 수 있는지가 더 중요했습니다. 다른 제품 후보였던 ChangeLens에서는 시점에 따른 지식 구조화와 평가 기준을 가져왔어요. [제품 선택 ADR](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/adr/0002-product-and-sources.md) | [공통 기술과 평가 기준](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/adr/0004-knowledge-and-engineering-principles.md)

저는 WSL 개발과 Windows 독립 검증을 분리하고, 개발, 검증, 제출 준비의 담당 범위와 최종 공개 조건을 정했습니다. Codex와 Claude를 활용해 구현, 테스트, 영상 제작을 진행했고 공식 폼 제출은 제가 맡았어요. 저장소에는 에이전트가 수행한 작업과 제가 내린 결정을 구분해 기록했습니다. [역할 배정 ADR](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/adr/0003-workspaces-and-authority.md) | [제출 권한과 영상 인계](https://github.com/procloudkim/2026-autorag-hackathon/blob/8df01e85e6a2fd81f35ed2ebde2482cd50c1f03f/records/operations/2026-12-10/adr/3002-submission-authorization.md)

## 구현에서 가장 중요했던 세 가지

| 설계 질문 | 구현과 검증 |
| --- | --- |
| 그날 어떤 정보를 쓸 수 있었나? | 공시 HTML과 보고서 PDF에서 공개일, 문단, 표를 추출해 DuckDB에 저장했습니다. 원문 바이트의 SHA-256과 정규화한 문자의 위치를 보존하고, 기업과 기준일로 후보를 제한해요. [수집 및 적재 실측](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/graph-etl-results.md) |
| 기업 간 관계가 어느 문장에서 나왔나? | Neo4j에 기업, 계약, 조건을 연결하고 각 관계에서 원문으로 돌아갈 수 있게 했습니다. 비어 있는 원문 폴더와 새 DB 네임스페이스에서 그래프를 재구축해 운영 스냅샷과 대조했어요. [독립 재구축 결과](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/evidence/isolated-graph-rebuild.json) |
| 모델이 인용을 고른 뒤 무엇을 검사하나? | AutoRAG Lite의 BM25가 후보를 찾고 OpenAI `gpt-6-luna`가 근거 구간을 선택합니다. 서비스가 원문과 대조한 후보 중에서 행사 Qwen `qwen3.7-plus`가 답변에 쓸 인용을 고릅니다. 신라젠 공시에서는 실제 발행금액 1,100억 원과 납입일 2019-03-21을 공식 문서와 대조했어요. [모델 호출과 원문 대조 기록](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/evidence/shillajen-model-citations.json) |

**재현 결과.** 독립 발행물 35건을 저장 문서 36개로 관리했고, 원문 구간 **180/180**의 지문과 위치를 확인했습니다. 기준일 내 추가 공시 **34/34건**이 들어갔고, 이후 대조 공시 9건은 모두 제외됐어요. 같은 원문으로 적재를 반복했을 때 새 행, 노드, 관계가 생기지 않았습니다. [데이터 명세](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/DATA_MANIFEST.md) | [검증 결과와 재현 명령](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/docs/graph-etl-results.md)

**검색 결과.** 세 가지 고정 질문에서 최종 인용을 질문당 네 개로 제한했습니다. 미리 지정한 근거 다섯 개 중 키워드 검색은 **2개**, BM25와 그래프를 결합한 검색은 **4개**를 찾았어요. 영풍제지에서는 두 근거를 모두 회수했지만, 태영건설 신용평가서 2쪽은 키워드 검색만 찾았습니다. 이 실험에서 측정한 값은 *지정 근거의 회수 건수*입니다. [사례별 평가표와 재현 방법](https://github.com/procloudkim/2026-autorag-hackathon/blob/5a8f3f43ae9cd816cf22a38d111f404aa173b9cb/EVALUATION.md)

## 결과를 다시 보며

**원문과 일치하는 인용도 질문에는 틀릴 수 있었습니다.** 마감 후 공개 앱에 담보 주식의 총수를 물었을 때 Qwen이 고른 문장은 별도 차입의 **465,000주**를 가리켰어요. 같은 결과의 계약표에는 올바른 합계 **13,256,667주**가 있었습니다. 공개 화면의 제목을 ‘Qwen이 선택한 원문 인용’으로 고치고, README에 합계 행을 찾는 법을 넣었습니다. 다음 평가에는 인용 문자열과 별도로 **계약 주체, 수량 단위, 개별 행과 합계**가 질문과 맞는지 확인하는 항목이 필요합니다. [실제 질문과 재현 절차](https://github.com/procloudkim/2026-autorag-hackathon/blob/8df01e85e6a2fd81f35ed2ebde2482cd50c1f03f/README.md) | [DART 원표](https://dart.fss.or.kr/report/viewer.do?rcpNo=20230818000424&dcmNo=9398790&eleId=15&offset=50791&length=14298&dtd=dart3.xsd)

**시연한 화면과 방문자가 여는 화면도 달랐습니다.** 마감 전에 공개한 영상에는 WSL 리서치 워크스페이스의 사례 라이브러리와 스크리너가 담겼습니다. 당시 Vercel 주소에서 방문자가 사용할 수 있던 것은 질문 폼이었어요. 폼에서 공시를 한 번 찾는 검사만으로는 영상의 탐색 기능까지 공개됐다고 판단할 수 없었습니다. 다음 공개 검증은 외부 브라우저에서 기업 선택, 사례 열기, 스크리너 탐색, 공식 원문 확인까지 수행하는 것을 기준으로 삼습니다. [당일 배포 및 회고](2026-12-10.md) | [두 진입점의 운영 구조](https://github.com/procloudkim/2026-autorag-hackathon/blob/8df01e85e6a2fd81f35ed2ebde2482cd50c1f03f/deploy/README.md)

**대회 결과는 탈락입니다.** 참가자가 확인한 결과이며, 공식 점수와 심사 사유는 확보하지 못했습니다. 위 두 가지는 제품에서 직접 재현한 문제입니다.

### 이력서에 사용할 요약

> 개인투자자용 공시 리서치 도구 RiskGraph의 제품 범위와 검증 기준을 정하고 AI 에이전트 개발을 조율했습니다. 기준일 필터, DuckDB 원문 저장, Neo4j 관계 조회를 연결해 원문 구간 180개를 대조했고, 세 사례에서 키워드 검색과 그래프 결합 검색의 근거 회수 결과를 비교했습니다.

## 대회 이후: 숫자는 DB가 답하고, 주장은 미리 정한 비교로 확인하기

대회에서 드러난 문제는 "원문과 일치하는 인용도 질문에는 틀릴 수 있다"였습니다. 합계를 물었는데 개별 계약의 465,000주가 나온 것처럼요. 그래서 숫자를 검색과 모델 선택에 맡기던 구조를 바꾸고, 제품의 목적도 **기업의 과거 공시에서 주의해서 볼 기업을 걸러 내는 것**으로 다시 정했습니다. 수치와 한계는 [결과 문서](../benchmark/facts.md)에, 결정과 그 이유는 [ADR 4001](../adr/4001-deterministic-facts.md)과 [ADR 4002](../adr/4002-watch-companies-and-behaviour-cases.md)에 있어요.

| 설계 질문 | 한 일 | 확인한 결과 |
| --- | --- | --- |
| 숫자를 어떻게 틀리지 않게 답하나 | 공시 표를 행 단위로 읽어 사실로 저장하고 조회로 답합니다. 모델은 숫자를 쓰지 않아요. | 공시 4,594건에서 사실 172,204건. 표본 300건에서 값이 틀린 것은 0건, 이름이 틀린 것은 3건 |
| 규칙이 못 읽는 표는 어떻게 하나 | 모델은 칸 번호만 가리키고, 규칙을 통과한 값만 저장합니다. | 가리킨 6,993건 중 5,930건 저장. 표본 300건에서 값이나 열 이름이 틀린 것은 0건, 행 이름이 빈약한 것은 27건 |
| 시간에 따라 바뀌는 값은 어떻게 다루나 | 한 공시와 그 정정들을 한 묶음으로 보고, 분석 기준일에 유효한 판만 답합니다. | 정정으로 바뀐 2,945쌍 모두 기준일에 맞는 값. 조회와 독립인 확인은 548개 중 458개 일치 |
| 어떤 행동이 주의 사건에 앞서는가 | 결과를 보기 전에 가설 네 개, 표본, 검정을 고정했습니다. 주의 기업 182곳마다 같은 시장과 자산 규모의 비교군 4곳을 짝지었어요. | 최대주주 변경, 전환사채 발행, 최대주주 주식 담보 제공이 보정 후에도 유의. 금전대여 가설은 틀렸음 |
| 질문을 어떻게 값에 연결하나 | 후보 항목을 글자 겹침으로 좁히고 모델이 번호로 고릅니다. | 바꿔 쓴 질문 100개에서 52%가 78%로 |

**틀렸던 것을 고친 기록도 남겼습니다.** 처음에는 30쌍으로 비교하려 했는데, 그 규모로는 실제 차이가 있어도 찾아낼 확률이 19~33%라는 계산이 나와 설계를 바꿨습니다. 코드 리뷰에서는 정정의 정정이 대체되지 않아 옛 값 74건이 유효한 값처럼 조회되던 결함과, 개인 관련 값의 차단에 빈틈이 있던 것을 찾아 고쳤어요. 상장폐지된 기업이 수집에서 통째로 빠져 있던 것은 알려진 사례를 테스트로 고정하면서 드러났습니다.

**아직 말할 수 없는 것**도 있습니다. 비교는 선행 관계이지 원인이 아니고, 짝지은 것은 시장과 자산 규모뿐입니다. 사건일은 2021년부터 2023년까지이며, 표본 대조는 모두 AI가 했습니다. 이 결과를 화면에 연결하는 일과 걸러 내는 기준을 정하는 일은 하지 않았어요.

