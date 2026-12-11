# 로컬 이슈 트래커

- 기능 명세는 `.scratch/<기능>/spec.md`에 저장합니다.
- 구현 이슈는 `.scratch/<기능>/issues/01-<이름>.md` 형식으로 한 건씩 작성하세요. 번호는 기능마다 `01`부터 시작합니다.
- 이슈 상단의 `Status:`에 분류 라벨을 적고, 하단의 `## Comments`에 대화와 후속 의견을 덧붙입니다.
- 스킬이 게시를 요청하면 해당 경로에 파일을 만드세요. 조회를 요청하면 전달받은 경로나 이슈 번호로 파일을 찾아 읽습니다.
- 구현을 마친 이슈는 `Status: resolved`로 바꿉니다.

## /wayfinder 탐색 작업

- 탐색 기록은 `.scratch/<작업>/map.md`의 `Notes`, `Decisions-so-far`, `Fog`에 정리합니다.
- 질문마다 `issues/NN-<이름>.md`를 만들고 본문에 질문을 적으세요. 번호는 `01`부터 시작하고 `Type:`은 `research`, `prototype`, `grilling`, `task` 중 하나를 씁니다.
- `research` 티켓의 조사 결과는 브랜치를 만들거나 푸시하지 않고 `.scratch/<작업>/research/<이름>.md`에 저장한 뒤 티켓의 `## Answer`에 경로를 적습니다.
- 선행 티켓은 `Blocked by: 01, 02` 형식으로 적습니다. 선행 티켓이 모두 `resolved`인 미해결 티켓 중 담당자가 없는 가장 낮은 번호를 선택하세요.
- 시작 전에 `Status: claimed`를 저장합니다. 완료하면 `## Answer`에 답을 적고 `Status: resolved`로 바꾼 뒤, `map.md`의 `Decisions-so-far`에 요약과 티켓 링크를 추가하세요.
