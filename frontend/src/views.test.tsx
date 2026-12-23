import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CompaniesUnavailable } from "./App";
import { AskResult } from "./components/AskResult";
import { readPhase } from "./lib/phase";
import { CasesTab } from "./tabs/CasesTab";
import { ExploreTab, ExploreView } from "./tabs/ExploreTab";
import { ScreenerResults, ScreenerTab } from "./tabs/ScreenerTab";
import type { AnalysisCard, AskResponse, Company, ScreenerResponse, WorkspaceResponse } from "./types";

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
});
