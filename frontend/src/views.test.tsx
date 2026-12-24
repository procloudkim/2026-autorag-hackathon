import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CompaniesUnavailable } from "./App";
import { AskResult } from "./components/AskResult";
import { readPhase } from "./lib/phase";
import { CasesTab } from "./tabs/CasesTab";
import { ExploreTab, ExploreView } from "./tabs/ExploreTab";
import { NumbersResult } from "./tabs/NumbersTab";
import { ScreenerResults, ScreenerTab } from "./tabs/ScreenerTab";
import type { AnalysisCard, AskResponse, ChosenQuote, Company, FactsResponse, PledgedTotal, ScreenerResponse, WorkspaceResponse } from "./types";

const DEADLINE = "분석 서버 응답이 늦어지고 있습니다. 잠시 후 다시 시도하세요.";
const EMPTY_RESULT_TEXTS = [
  "0건",
  "0개",
  "표시할 문서가 없습니다",
  "표시할 관계가 없습니다",
  "일치한 유형이 없습니다",
  "일치하는 기업이 없습니다",
  "판단 유보",
];

const html = (element: ReactElement) => renderToStaticMarkup(element);
const noop = () => undefined;

it("기업 목록 장애 중에는 검색 결과 대신 재시도와 별도 조회 경로를 제공한다", () => {
  const markup = html(<CompaniesUnavailable message="요청 보관소에 연결할 수 없습니다." onRetry={noop} />);
  expect(markup).toContain('role="alert"');
  expect(markup).toContain("요청 보관소에 연결할 수 없습니다.");
  expect(markup).toContain("다시 시도");
  expect(markup).toContain('href="https://riskgraph-history.vercel.app/"');
  expect(markup).toContain('href="https://procloudkim.github.io/2026-autorag-hackathon/');
  expect(markup).toContain("녹화");
  for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
});

const companies: Company[] = [
  {
    name: "신라젠",
    dart_corp_code: "00000001",
    stock_code: "215600",
    default_as_of: "2019-03-21",
    default_question: null,
    case_id: null,
  },
];

function workspace(overrides: Partial<WorkspaceResponse> = {}): WorkspaceResponse {
  return {
    company: "신라젠",
    as_of: "2019-03-21",
    snapshot: { namespace: "ns", run_id: "run" },
    coverage: { status: "ok", document_count: 1, evidence_count: 0, relation_count: 0, risk_relation_count: 0 },
    documents: [
      {
        document_id: "d1",
        title: "주요사항보고서(전환사채권발행결정)",
        published_at: "2019-03-20",
        source_url: "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1",
        patterns: [{ code: "cb", label: "전환사채 발행" }],
        evidence_ids: [],
      },
    ],
    relations: [],
    evidence: {},
    notices: [],
    ...overrides,
  };
}

const noEvidence = workspace({
  as_of: "2019-03-18",
  coverage: { status: "no_evidence", document_count: 0, evidence_count: 0, relation_count: 0, risk_relation_count: 0 },
  documents: [],
});

function exploreView(props: Partial<Parameters<typeof ExploreView>[0]>) {
  return html(
    <ExploreView
      companies={companies}
      company="신라젠"
      asOf="2019-03-21"
      phase="loading"
      workspace={null}
      error={null}
      selection={null}
      onSelect={noop}
      onCompanyChange={noop}
      onAsOfChange={noop}
      onRetry={noop}
      {...props}
    />,
  );
}

describe("읽기 단계", () => {
  it("오류가 있으면 이전 데이터가 남아 있어도 오류다", () => {
    expect(readPhase(true, workspace(), DEADLINE)).toBe("error");
  });

  it("요청 조건이 없으면 대기, 응답 전이면 불러오는 중, 본문이 있으면 준비다", () => {
    expect(readPhase(false, null, null)).toBe("idle");
    expect(readPhase(true, null, null)).toBe("loading");
    expect(readPhase(true, workspace(), null)).toBe("ready");
  });
});

describe("기업 탐색 화면", () => {
  it("조회가 실패하거나 시간 초과면 오류 안내만 보이고 건수와 빈 결과 문구는 없다", () => {
    const markup = exploreView({ phase: "error", error: DEADLINE, workspace: noEvidence });

    expect(markup).toContain('role="alert"');
    expect(markup).toContain(DEADLINE);
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
    expect(markup).not.toContain("불러오는 중");
    expect(markup).not.toContain("근거 패널");
    expect(markup).not.toContain("관계 그래프");
  });

  it("오류 상태에서도 기업과 기준일을 바꿀 수 있고 다시 시도할 수 있다", () => {
    const markup = exploreView({ phase: "error", error: DEADLINE });

    expect(markup).toContain('id="company-select"');
    expect(markup).toContain('id="asof-input"');
    expect(markup).toContain("다시 시도");
  });

  it("불러오는 동안에는 자리 표시만 보이고 건수와 빈 결과 문구는 없다", () => {
    const markup = exploreView({ phase: "loading" });

    expect(markup).toContain('aria-busy="true"');
    expect(markup).not.toContain('role="alert"');
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
  });

  it("200 본문의 범위 상태가 no_evidence일 때만 판단 유보를 보인다", () => {
    const withheld = exploreView({ phase: "ready", workspace: noEvidence, asOf: "2019-03-18" });
    const sufficient = exploreView({ phase: "ready", workspace: workspace() });

    expect(withheld).toContain("판단 유보. 선택한 기준일까지 공개된 근거가 없습니다.");
    expect(withheld).toContain("기준일 2019-03-18 이내 0건");
    expect(sufficient).not.toContain("판단 유보");
    expect(sufficient).toContain("기준일 2019-03-21 이내 1건");
    expect(sufficient).toContain("주요사항보고서(전환사채권발행결정)");
  });

  it("기준일이 올바르지 않으면 결과 대신 선택 안내를 보인다", () => {
    const markup = exploreView({ phase: "idle", asOf: "" });

    expect(markup).toContain("기업과 분석 기준일을 선택하세요.");
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
  });
});

function screenerBody(overrides: Partial<ScreenerResponse> = {}): ScreenerResponse {
  return {
    as_of: "2023-08-31",
    scope: "verified",
    snapshot: { namespace: "ns", run_id: "run" },
    universe: { company_count: 4, document_count: 10, first_published_at: null, last_published_at: null },
    patterns: [{ code: "cb", label: "전환사채 발행", description: "설명" }],
    selected: [],
    min_matches: 1,
    rows: [],
    insufficient: [],
    disclaimer: "일치 수는 위법 가능성을 뜻하지 않습니다.",
    ...overrides,
  };
}

function screenerResults(props: Partial<Parameters<typeof ScreenerResults>[0]>) {
  return html(
    <ScreenerResults
      phase="loading"
      data={null}
      error={null}
      asOf="2023-08-31"
      expanded={null}
      onToggle={noop}
      onOpenCompany={noop}
      onRetry={noop}
      {...props}
    />,
  );
}

describe("스크리너 결과", () => {
  it("조회가 실패하면 오류 안내만 보이고 빈 결과 문구와 건수는 없다", () => {
    const markup = screenerResults({ phase: "error", error: DEADLINE, data: screenerBody() });

    expect(markup).toContain('role="alert"');
    expect(markup).toContain(DEADLINE);
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
    expect(markup).not.toContain("<table");
  });

  it("불러오는 동안에는 자리 표시만 보인다", () => {
    const markup = screenerResults({ phase: "loading", data: screenerBody() });

    expect(markup).toContain('aria-busy="true"');
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
  });

  it("200 본문에 일치 기업이 없을 때만 빈 결과 문구를 보인다", () => {
    const markup = screenerResults({ phase: "ready", data: screenerBody() });

    expect(markup).toContain("선택한 조건과 기준일에 일치하는 기업이 없습니다.");
    expect(markup).toContain("0개");
  });

  it("첫 화면은 응답 전이므로 빈 결과 문구 없이 자리 표시를 보인다", () => {
    const markup = html(<ScreenerTab initialAsOf="2023-08-31" initialConditions={[]} onOpenCompany={noop} />);

    expect(markup).toContain('aria-busy="true"');
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
  });
});

describe("좁은 화면과 빈 그래프", () => {
  const relation = {
    from: "신라젠",
    kind: "ANNOUNCED_BOND_ISSUANCE",
    to: "신라젠 제30회 전환사채",
    path_kind: "risk" as const,
    stance: "risk",
    evidence_id: "e1",
    document_id: "d1",
    published_at: "2019-03-20",
  };

  it("스크리너 조건 묶음은 자리가 모자라면 다음 줄로 내려가 한 글자 폭으로 눌리지 않는다", () => {
    const markup = html(<ScreenerTab initialAsOf="2023-08-31" initialConditions={[]} onOpenCompany={noop} />);

    const classes = /<fieldset class="([^"]*)"/.exec(markup)?.[1].split(" ") ?? [];

    expect(classes).toEqual(expect.arrayContaining(["min-w-0", "grow", "basis-72"]));
    expect(classes).not.toContain("flex-1");
  });

  it("오류 안내는 패널 배경에 묻히지 않도록 전용 경고 모양을 쓴다", () => {
    const markup = exploreView({ phase: "error", error: DEADLINE });

    expect(markup).toMatch(/<div role="alert" class="panel banner-error /);
    expect(markup).not.toContain("bg-amber-50");
  });

  it("스크리너 표의 기업 칸은 좁은 화면에서도 이름을 한 줄로 유지한다", () => {
    const row = {
      company: "티와이홀딩스",
      dart_corp_code: "01497869",
      matched_count: 1,
      latest_matched_at: "2023-08-30",
      document_count: 18,
      matched: [],
      workspace: false,
      market: "유가증권",
    };
    const markup = screenerResults({ phase: "ready", data: screenerBody({ rows: [row] }) });

    expect(markup).toMatch(/<td class="whitespace-nowrap"><button[^>]*aria-expanded="false"/);
  });

  it("기업 탐색은 남는 높이를 채워 내용이 짧아도 질문 입력줄이 화면 아래에 붙는다", () => {
    const markup = html(
      <ExploreTab
        companies={companies}
        company="신라젠"
        asOf="2019-03-21"
        question=""
        onCompanyChange={noop}
        onAsOfChange={noop}
        onQuestionChange={noop}
      />,
    );

    expect(markup.startsWith('<div class="flex flex-1 flex-col">')).toBe(true);
  });

  it("관계가 없으면 빈 그래프 영역을 접고 안내 문장만 보인다", () => {
    const empty = exploreView({ phase: "ready", workspace: noEvidence });
    const drawn = exploreView({ phase: "ready", workspace: workspace({ relations: [relation] }) });

    expect(empty).toContain("표시할 관계가 없습니다.");
    expect(empty).toMatch(/<div class="hidden" role="img" aria-label="관계 그래프/);
    expect(drawn).not.toMatch(/<div class="hidden" role="img" aria-label="관계 그래프/);
  });
});

describe("사례 라이브러리", () => {
  it("첫 화면은 응답 전이므로 자리 표시만 보인다", () => {
    const markup = html(<CasesTab onOpenWorkspace={noop} onOpenScreener={noop} />);

    expect(markup).toContain('aria-busy="true"');
    for (const text of EMPTY_RESULT_TEXTS) expect(markup).not.toContain(text);
  });
});

// 공개 응답에는 question 필드가 없습니다.
function askBody(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    company: "신라젠",
    as_of: "2019-03-21",
    display: "cards",
    withheld_reason: null,
    cards: [],
    warnings: [],
    summary: {
      eligible: 0,
      candidate_document_count: 0,
      graph_status: "ok",
      graph_path_count: 0,
      autorag_status: "ok",
      autorag_methods: [],
      openai_status: "skipped",
      qwen_status: "skipped",
    },
    receipt: {},
    ...overrides,
  };
}

const card: AnalysisCard = { title: "전환사채 발행 경로", path_kind: "risk", summary: "요약" };
const WITHHELD_HEADING = /<h3[^>]*>판단 유보<\/h3>/;

describe("질문 분석 결과", () => {
  it("응답에 질문이 없어도 사용자가 제출한 질문을 보여 준다", () => {
    const markup = html(<AskResult result={askBody({ cards: [card] })} question="제30회 전환사채 납입일은?" />);

    expect(markup).toContain("질문: 제30회 전환사채 납입일은?");
    expect(markup).not.toContain("undefined");
  });

  it("검색에 더한 공시의 이름을 질문 아래에 적는다", () => {
    const shown = (words?: string[]) => html(<AskResult result={askBody({ cards: [card], filing_words: words })} question="q" />);

    expect(shown(["채무보증금액", "채무보증 총 잔액"])).toContain("함께 찾은 이름: 채무보증금액, 채무보증 총 잔액");
    expect(shown([])).not.toContain("함께 찾은 이름");
    expect(shown()).not.toContain("함께 찾은 이름");
  });

  it("표시 보류 응답은 판단 유보와 사유를 보인다", () => {
    const markup = html(
      <AskResult result={askBody({ display: "withheld", withheld_reason: "계보가 맞지 않습니다." })} question="q" />,
    );

    expect(markup).toMatch(WITHHELD_HEADING);
    expect(markup).toContain("계보가 맞지 않습니다.");
  });

  it("카드가 없고 경고가 있으면 판단 유보를 보인다", () => {
    const markup = html(
      <AskResult result={askBody({ warnings: ["기준일까지 공개된 근거가 없습니다."] })} question="q" />,
    );

    expect(markup).toMatch(WITHHELD_HEADING);
    expect(markup).toContain("기준일까지 공개된 근거가 없습니다.");
  });

  it("카드가 없고 경고도 없으면 판단 유보라고 하지 않는다", () => {
    const markup = html(<AskResult result={askBody()} question="q" />);

    expect(markup).not.toContain("판단 유보");
    expect(markup).toContain("응답에 표시할 경로 카드가 없습니다.");
  });

  it("카드가 있으면 경고가 있어도 판단 유보라고 하지 않는다", () => {
    const markup = html(<AskResult result={askBody({ cards: [card], warnings: ["일부 근거 누락"] })} question="q" />);

    expect(markup).not.toMatch(WITHHELD_HEADING);
    expect(markup).toContain("전환사채 발행 경로");
  });

  const OUTAGES: [string, Partial<AskResponse["summary"]>][] = [
    ["검색 서버 장애", { autorag_status: "unavailable" }],
    ["그래프 DB 장애", { graph_status: "unavailable" }],
    ["그래프 불일치", { graph_status: "inconsistent_lineage" }],
  ];

  it.each(OUTAGES)("%s를 근거 부족으로 표시하지 않는다", (_, status) => {
    const body = askBody({ warnings: ["확인하지 못해 판단을 유보합니다."], summary: { ...askBody().summary, ...status } });
    const markup = html(<AskResult result={body} question="q" />);

    expect(markup).toMatch(WITHHELD_HEADING);
    expect(markup).not.toContain("근거가 충분하지 않습니다");
    expect(markup).toContain("확인하지 못해 관계와 인용을 표시하지 않았습니다. 공시에 근거가 없다는 뜻은 아닙니다.");
  });

  it("장애 없이 근거를 찾지 못하면 근거가 부족하다고 알린다", () => {
    const markup = html(<AskResult result={askBody({ warnings: ["적격 근거를 찾지 못했습니다."] })} question="q" />);

    expect(markup).toContain("기준일까지 공개된 근거가 충분하지 않습니다.");
  });
});

const answeredTotal: Extract<PledgedTotal, { status: "answered" }> = {
  status: "answered",
  value: "5,089,947",
  row_sum: "5,089,947",
  contracts: 8,
  decision: "supported",
  holder: "(주)대양홀딩스컴퍼니",
  document_id: "DART-20230725000371",
  title: "주식등의대량보유상황보고서(일반)",
  published_at: "2023-07-25",
  source_url: "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20230725000371",
};

describe("저장한 담보 주식의 합계", () => {
  const withTotal = (total?: PledgedTotal | null, warnings = ["AutoRAG 응답을 확인하지 못했습니다."]) =>
    html(<AskResult result={askBody({ pledged_total: total, warnings })} question="q" />);

  it("값, 보고자, 공개일과 원문 링크가 경고보다 먼저 나온다", () => {
    const markup = withTotal(answeredTotal);

    expect(markup.indexOf("5,089,947주")).toBeGreaterThan(0);
    expect(markup.indexOf("5,089,947주")).toBeLessThan(markup.indexOf("AutoRAG 응답을"));
    expect(markup).toContain("(주)대양홀딩스컴퍼니의 보고서에 적힌 신라젠 주식의 담보 합계입니다.");
    expect(markup).toContain("공개일 2023-07-25");
    expect(markup).toContain(`href="${answeredTotal.source_url}"`);
    expect(markup).toContain("계약 8건의 주식 수를 더한 값과 같습니다.");
    expect(markup).toContain("검색이나 AI 모델을 거치지 않고, 저장한 공시 표에서 읽은 값입니다.");
  });

  it("아래에 판단 유보가 나올 때만 이 합계에는 해당하지 않는다고 밝힌다", () => {
    const notWithdrawn = "이 합계에는 해당하지 않습니다.";

    expect(withTotal(answeredTotal)).toContain(notWithdrawn);
    expect(withTotal(answeredTotal, [])).not.toContain(notWithdrawn);
  });

  it("적힌 합계와 행의 합이 다르면 두 값을 모두 보인다", () => {
    const markup = withTotal({ ...answeredTotal, row_sum: "5,089,957", decision: "qualified" });

    expect(markup).toContain("5,089,947주");
    expect(markup).toContain("5,089,957주");
    expect(markup).toContain("적힌 합계와 다릅니다. 어느 숫자가 맞는지는 판단하지 않았습니다.");
    expect(markup).toMatch(/chip-risk[^>]*>계약별 합과 다름</);
  });

  it("행을 모두 확인하지 못했으면 검산하지 않았다고 밝힌다", () => {
    const markup = withTotal({ ...answeredTotal, row_sum: null, decision: "qualified" });

    expect(markup).toContain("더한 값과 비교하지 않았습니다.");
    expect(markup).not.toMatch(/null|계약별 합과/);
  });

  it("합계를 정하지 못했거나 저장소가 없으면 숫자 대신 이유를 보인다", () => {
    const undecided = withTotal({ status: "undecided" });
    const absent = withTotal({ status: "not_stored" });
    const later = withTotal({ status: "not_collected", until: "2023-08-31" });
    const missing = withTotal({ status: "not_connected" });

    expect(undecided).toContain("합계를 하나로 정하지 못했습니다.");
    expect(undecided).toContain("담보로 맡긴 주식은 모두 몇 주인가요?");
    expect(later).toContain("기준일을 2023-08-31이나 그 이전으로 바꿔 다시 질문해 주세요.");
    expect(missing).toContain("데이터베이스가 연결되지 않아");
    expect(missing).toContain("docs/workspace.md");
    expect(absent).toContain("담보로 맡긴 주식이 없다는 뜻은 아닙니다.");
    expect(absent).toContain("기준일을 2023-08-31로 두면");
    for (const markup of [undecided, absent, later, missing]) expect(markup).not.toMatch(/[0-9]주</);
  });

  it("합계를 답했으면 근거가 부족하다는 말과 섞지 않는다", () => {
    const markup = withTotal(answeredTotal, ["두 단계 관계가 없어 판단을 유보합니다."]);

    expect(markup).not.toContain("기준일까지 공개된 근거가 충분하지 않습니다.");
    expect(markup).toContain("기업 사이의 관계는 기준일까지 공개된 근거로 확인하지 못했습니다.");
  });

  it("합계를 묻지 않은 답과 공개 응답에는 합계 칸이 없다", () => {
    for (const total of [null, undefined]) expect(withTotal(total)).not.toContain("담보 주식 합계");
  });
});

describe("모델이 고른 원문", () => {
  const chosen: ChosenQuote = {
    evidence_id: "e1",
    document_id: "d1",
    title: "증권 발행결과(자율공시)",
    published_at: "2019-03-21",
    source_url: "https://example.org/report",
    location: "본문",
    page: 0,
    quote: "회차 전환가액 𝟛𝟘 57,200 납입일 2019-03-22",
    line_starts: [8, 18],
    later_days: ["2019-03-22"],
  };
  const answered = (selected: ChosenQuote[] = [chosen]) =>
    html(<AskResult result={askBody({ selected, cards: [card], warnings: ["색인 갱신이 필요합니다."] })} question="q" />);

  it("경고와 관계 카드보다 먼저 나오고 문서 이름, 공개일과 원문 링크가 붙는다", () => {
    const markup = answered();
    const place = markup.indexOf("질문에 맞춰 고른 원문");

    expect(place).toBeGreaterThan(0);
    expect(place).toBeLessThan(markup.indexOf("색인 갱신이 필요합니다."));
    expect(place).toBeLessThan(markup.indexOf("전환사채 발행 경로"));
    expect(markup).toContain("증권 발행결과(자율공시)");
    expect(markup).toContain("공개일 2019-03-21");
    expect(markup).toContain('href="https://example.org/report"');
    expect(markup).toContain("모델이 새로 쓴 문장은 없습니다.");
  });

  it("표의 행이 시작하는 자리에서 줄을 바꾼다", () => {
    expect(answered()).toContain("회차 전환가액\n𝟛𝟘 57,200\n납입일 2019-03-22");
  });

  it("생년월일과 전화번호를 별표로 가린 원문에는 가렸다는 설명이 붙는다", () => {
    const note = "생년월일과 전화번호로 보이는 숫자는 별표로 가렸습니다.";
    expect(answered([{ ...chosen, quote: "주주 홍길동 ****** 1,000주" }])).toContain(note);
    expect(answered()).not.toContain(note);
  });

  it("표의 제목과 열 이름이 인용문 밖에 있으면 인용문 앞에 적는다", () => {
    const markup = answered([{ ...chosen, names_above: ["나. 요약 별도재무정보 (단위 : 천원)", "2023년"] }]);

    expect(markup).toContain("표의 제목과 열, 항목 이름: 나. 요약 별도재무정보 (단위 : 천원), 2023년");
    expect(markup.indexOf("표의 제목과 열, 항목 이름")).toBeLessThan(markup.indexOf("quote-block"));
    expect(answered()).not.toContain("표의 제목과 열, 항목 이름");
  });

  it("기준일보다 뒤의 날짜가 적힌 원문에는 예정이라는 설명을 붙인다", () => {
    expect(answered()).toContain("기준일(2019-03-21)보다 뒤인 2019-03-22이 적혀 있습니다.");
    expect(answered([{ ...chosen, later_days: [] }])).not.toContain("보다 뒤인");
  });

  it("고른 원문이 없으면 이 칸도 없다", () => {
    expect(answered([])).not.toContain("질문에 맞춰 고른 원문");
    expect(html(<AskResult result={askBody({ cards: [card] })} question="q" />)).not.toContain("질문에 맞춰 고른 원문");
  });

  it("모델이 고르지 않았으면 안내 다음에 질문과 가까운 원문을 보여 주고, 답이 아닐 수 있다고 적는다", () => {
    const markup = html(
      <AskResult result={askBody({ closest: [chosen], cards: [card], warnings: ["Qwen 키가 없습니다."] })} question="q" />,
    );
    const place = markup.indexOf("질문과 가까운 원문</h3>");

    expect(place).toBeGreaterThan(markup.indexOf("Qwen 키가 없습니다."));
    expect(place).toBeLessThan(markup.indexOf("전환사채 발행 경로"));
    expect(markup).toContain("아래 원문은 모델이 고른 답이 아닙니다.");
    expect(markup).toContain("보다 뒤인 2019-03-22이 적혀 있습니다.");
    expect(markup).not.toContain("질문에 맞춰 고른 원문");
  });

  it("모델이 고른 원문이 있으면 질문과 가까운 원문은 보여 주지 않는다", () => {
    expect(html(<AskResult result={askBody({ selected: [chosen], closest: [chosen] })} question="q" />)).not.toContain(
      "질문과 가까운 원문",
    );
  });

  it("검색이나 그래프가 멈췄어도 가까운 원문을 보여 주고, 관계만 확인하지 못했다고 적는다", () => {
    const down = askBody({
      closest: [chosen],
      cards: [],
      warnings: ["AutoRAG 응답을 확인하지 못했습니다."],
      summary: { ...askBody().summary, autorag_status: "unavailable" },
    });
    const markup = html(<AskResult result={down} question="q" />);

    expect(markup).toContain("질문과 가까운 원문");
    expect(markup).toContain("확인하지 못해 기업 사이의 관계를 표시하지 않았습니다.");
  });

  it("쪽수는 쪽이 있는 PDF에만 적는다", () => {
    expect(answered()).not.toContain("(p.");
    expect(answered([{ ...chosen, page: 2 }])).toContain("(p.2)");
  });

  it("관계의 제목과 경로에는 접수번호가 섞이지 않는다", () => {
    const entities = ["신라젠", "사업보고서 [DART-20190401004453]"];
    const provenance = { ...card, title: entities.join(" → "), graph_path: { entities, relations: ["FILED_DISCLOSURE"] } };
    const markup = html(<AskResult result={askBody({ cards: [provenance] })} question="q" />);

    expect(markup).toContain("신라젠 → 사업보고서</h3>");
    expect(markup).not.toContain("DART-20190401004453");
  });
});

describe("숫자 찾기", () => {
  const facts = (overrides: Partial<FactsResponse> = {}): FactsResponse => ({
    status: "ready", company: "가나", as_of: "2023-08-31", question: "보증한 돈은 얼마인가요?", pledged_total: null, items: [], by_meaning: true, ...overrides,
  });
  const value = (text: string, day: string, company = "가나(주)") => ({
    value: text, company, published_at: day, title: "타인에대한채무보증결정", source_url: `https://example.org/${day}`, held: false, note: null, named_by_model: false,
  });

  it("항목 이름, 공개일, 값, 원문 링크를 함께 보여 주고 모두 몇 건인지 알린다", () => {
    const markup = html(<NumbersResult result={facts({ items: [
      { form: "타인에대한채무보증결정", item: "4. 채무보증내역 > 채무보증금액(원)", row: null, column: null, count: 7,
        values: [value("7,000", "2023-08-20"), value("5,000", "2023-08-10", "옛이름")] },
      { form: "타인에대한채무보증결정", item: "", row: "다라법인", column: "채무보증잔액(원)", count: 1, values: [value("900", "2023-08-20")] },
    ] })} />);
    expect(markup).toContain("<h3 class=\"text-base\">채무보증금액(원)</h3>");
    expect(markup).toContain("<h3 class=\"text-base\">다라법인, 채무보증잔액(원)</h3>");
    expect(markup).toContain("타인에대한채무보증결정, 4. 채무보증내역");
    for (const text of ["7,000", "2023-08-20", "5,000", "2023-08-10", 'href="https://example.org/2023-08-20"']) expect(markup).toContain(text);
    expect(markup).toContain("찾은 값 7개 중 최근 2개입니다.");
    expect(markup.match(/공시에 적힌 기업 이름/g)).toHaveLength(1);
    expect(markup).toContain("공시에 적힌 기업 이름: 옛이름");
    expect(markup).toContain("보증한 돈은 얼마인가요?");
  });

  it("글자만 비교했을 때는 뜻까지 비교하는 방법을 알린다", () => {
    const items = [{ form: "계약", item: "금액", row: null, column: null, count: 1, values: [value("7,000", "2023-08-20")] }];
    expect(html(<NumbersResult result={facts({ items })} />)).toContain("질문과 글자나 뜻이 가까운 항목부터");
    const letters = html(<NumbersResult result={facts({ items, by_meaning: false })} />);
    expect(letters).toContain("질문과 글자가 가까운 항목부터");
    expect(letters).toContain("벡터");
  });

  it("항목 이름을 AI 모델이 가리킨 값에만 그 사실을 적는다", () => {
    const markup = html(<NumbersResult result={facts({ items: [{ form: "계약", item: "금액", row: null, column: null, count: 2,
      values: [{ ...value("7,000", "2023-08-20"), named_by_model: true }, value("5,000", "2023-08-10")] }] })} />);
    expect(markup.match(/AI 모델이 이 값의 항목 이름을/g)).toHaveLength(1);
  });

  it("값을 확정할 수 없으면 그 이유를 값과 함께 적는다", () => {
    const held = { ...value("-", "2023-08-20"), held: true, note: "빈칸으로 해당 값을 확인할 수 없습니다." };
    const markup = html(<NumbersResult result={facts({ items: [{ form: "계약", item: "금액", row: null, column: null, count: 1, values: [held] }] })} />);
    expect(markup).toContain("값을 확정할 수 없습니다");
    expect(markup).toContain("빈칸으로 해당 값을 확인할 수 없습니다.");
  });

  it("찾지 못한 것, DB가 연결되지 않은 것, 담보 합계를 구별한다", () => {
    expect(html(<NumbersResult result={facts()} />)).toContain("항목을 찾지 못했습니다");
    const missing = html(<NumbersResult result={facts({ status: "not_connected" })} />);
    expect(missing).toContain("데이터베이스가 연결되지 않았습니다");
    expect(missing).not.toContain("찾지 못했습니다");
    const total = html(<NumbersResult result={facts({ pledged_total: { status: "undecided" } })} />);
    expect(total).toContain("담보 주식 합계");
    expect(total).not.toContain("찾지 못했습니다");
  });
});
