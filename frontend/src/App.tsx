import { useEffect, useMemo, useState } from "react";
import { errorMessage, fetchCompanies, isAbort } from "./api";
import { ErrorBanner, Placeholder, SourceLink } from "./components/Chips";
import { formatCount, shortId } from "./lib/format";
import { CasesTab } from "./tabs/CasesTab";
import { ExploreTab } from "./tabs/ExploreTab";
import { NumbersTab } from "./tabs/NumbersTab";
import { ScreenerTab } from "./tabs/ScreenerTab";
import type { CaseItem, CompaniesResponse, TabKey } from "./types";

const TABS: { key: TabKey; label: string }[] = [
  { key: "explore", label: "기업 탐색" },
  { key: "numbers", label: "숫자 찾기" },
  { key: "screener", label: "스크리너" },
  { key: "cases", label: "사례 라이브러리" },
];

interface ScreenerPreset {
  asOf: string;
  conditions: string[];
  version: number;
}

export function CompaniesUnavailable({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-10 sm:py-16" aria-labelledby="companies-unavailable">
      <h1 id="companies-unavailable" className="mb-3 text-xl">기업 목록을 불러오지 못했습니다</h1>
      <ErrorBanner message={message} onRetry={onRetry} />
      <p className="mt-6 text-sm text-ink-2">
        별도 페이지에서 기업별 공시 이력을 검색하거나 영풍제지의 담보계약을 원문과 대조하는 과정을 볼 수 있어요.
      </p>
      <div className="mt-3 flex flex-wrap gap-x-6 gap-y-3">
        <SourceLink url="https://riskgraph-history.vercel.app/" label="공시 이력 검색" />
        <SourceLink url="https://procloudkim.github.io/2026-autorag-hackathon/" label="영풍제지 녹화 데모 보기 (2분 34초)" />
      </div>
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState<TabKey>("explore");
  const [data, setData] = useState<CompaniesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [companiesAttempt, setCompaniesAttempt] = useState(0);
  const [company, setCompany] = useState("");
  const [asOf, setAsOf] = useState("");
  const [question, setQuestion] = useState("");
  const [preset, setPreset] = useState<ScreenerPreset | null>(null);

  const companies = useMemo(() => data?.companies ?? [], [data]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCompanies(controller.signal)
      .then((response) => {
        const first = response.companies[0];
        setCompany(first.name);
        setAsOf(first.default_as_of);
        setQuestion(first.default_question ?? "");
        setData(response);
      })
      .catch((reason) => {
        if (!isAbort(reason)) setError(errorMessage(reason));
      });
    return () => controller.abort();
  }, [companiesAttempt]);

  function retryCompanies() {
    setError(null);
    setCompaniesAttempt((previous) => previous + 1);
  }

  const latestAsOf = useMemo(
    () => companies.reduce((latest, item) => (item.default_as_of > latest ? item.default_as_of : latest), ""),
    [companies],
  );

  function openCompany(name: string, date?: string, prompt?: string) {
    const target = companies.find((item) => item.name === name);
    setCompany(name);
    setAsOf(date ?? target?.default_as_of ?? asOf);
    setQuestion(prompt ?? target?.default_question ?? "");
    setTab("explore");
  }

  function openScreener(item: CaseItem) {
    setPreset((current) => ({
      asOf: item.benchmark_as_of,
      conditions: item.patterns.map((pattern) => pattern.code),
      version: (current?.version ?? 0) + 1,
    }));
    setTab("screener");
  }

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-surface px-3 sm:gap-6 sm:px-4">
        <div className="flex items-baseline gap-2">
          <span className="whitespace-nowrap text-lg font-semibold tracking-tight text-ink">RiskGraph</span>
          <span className="hidden text-xs text-muted lg:inline">기업 공시 리서치 워크스페이스</span>
        </div>
        <nav aria-label="주요 화면" className="min-w-0 overflow-x-auto">
          <div role="tablist" className="flex h-14 items-stretch gap-1">
            {TABS.map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                disabled={!data}
                id={`tab-${item.key}`}
                aria-selected={tab === item.key}
                aria-controls={`view-${item.key}`}
                className={`shrink-0 whitespace-nowrap border-b-2 px-2 text-sm sm:px-3 ${
                  tab === item.key
                    ? "border-accent font-semibold text-ink"
                    : "border-transparent text-ink-2 hover:text-ink"
                }`}
                onClick={() => setTab(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>
        </nav>
        {data && (
          <div className="tnum ml-auto hidden shrink-0 items-center gap-2 text-xs text-ink-2 md:flex" title={data.snapshot.run_id}>
            <span className="chip chip-fact">
              스냅샷 <span className="font-mono">{shortId(data.snapshot.run_id)}</span>
            </span>
            <span className="hidden sm:inline">문서 수 {formatCount(data.snapshot.document_count)}</span>
          </div>
        )}
      </header>

      <main className="flex flex-1 flex-col">
        {error && <CompaniesUnavailable message={error} onRetry={retryCompanies} />}
        {!data && !error && (
          <div className="p-3">
            <div className="panel">
              <Placeholder rows={6} />
            </div>
          </div>
        )}
        {data && (
          <>
            <div
              role="tabpanel"
              id="view-explore"
              aria-labelledby="tab-explore"
              hidden={tab !== "explore"}
              className={tab === "explore" ? "flex flex-1 flex-col" : ""}
            >
              <ExploreTab
                companies={companies}
                company={company}
                asOf={asOf}
                question={question}
                onCompanyChange={(name) => openCompany(name)}
                onAsOfChange={setAsOf}
                onQuestionChange={setQuestion}
              />
            </div>
            {tab === "numbers" && (
              <div role="tabpanel" id="view-numbers" aria-labelledby="tab-numbers">
                <NumbersTab />
              </div>
            )}
            {tab === "screener" && (
              <div role="tabpanel" id="view-screener" aria-labelledby="tab-screener">
                <ScreenerTab
                  key={preset?.version ?? 0}
                  initialAsOf={preset?.asOf ?? latestAsOf}
                  initialConditions={preset?.conditions ?? []}
                  onOpenCompany={(name, date) => openCompany(name, date)}
                />
              </div>
            )}
            {tab === "cases" && (
              <div role="tabpanel" id="view-cases" aria-labelledby="tab-cases">
                <CasesTab
                  onOpenWorkspace={(item) => openCompany(item.company, item.benchmark_as_of, item.question)}
                  onOpenScreener={openScreener}
                />
              </div>
            )}
          </>
        )}
      </main>

      <footer className="border-t border-line bg-surface px-4 py-2 text-xs text-muted">
        RiskGraph는 투자 권유나 매매 판단을 제공하지 않습니다. 원문 인용은 네 기업의 공시에만 있고, 시장 전체
        스크리너는 공시 제목과 접수일만 사용해요. 숫자 찾기는 따로 저장한 공시의 표에서 읽은 값을 보여 줍니다.
      </footer>
    </div>
  );
}
