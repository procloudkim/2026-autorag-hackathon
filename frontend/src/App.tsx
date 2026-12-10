import { useEffect, useMemo, useState } from "react";
import { errorMessage, fetchCompanies, isAbort } from "./api";
import { ErrorBanner, Placeholder } from "./components/Chips";
import { formatCount, shortId } from "./lib/format";
import { CasesTab } from "./tabs/CasesTab";
import { ExploreTab } from "./tabs/ExploreTab";
import { ScreenerTab } from "./tabs/ScreenerTab";
import type { CaseItem, CompaniesResponse, TabKey } from "./types";

const TABS: { key: TabKey; label: string }[] = [
  { key: "explore", label: "기업 탐색" },
  { key: "screener", label: "스크리너" },
  { key: "cases", label: "사례 라이브러리" },
];

interface ScreenerPreset {
  asOf: string;
  conditions: string[];
  version: number;
}

export default function App() {
  const [tab, setTab] = useState<TabKey>("explore");
  const [data, setData] = useState<CompaniesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [company, setCompany] = useState("");
  const [asOf, setAsOf] = useState("");
  const [question, setQuestion] = useState("");
  const [preset, setPreset] = useState<ScreenerPreset | null>(null);

  const companies = useMemo(() => data?.companies ?? [], [data]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCompanies(controller.signal)
      .then((response) => {
        setData(response);
        const first = response.companies[0];
        if (first) {
          setCompany(first.name);
          setAsOf(first.default_as_of);
          setQuestion(first.default_question ?? "");
        }
      })
      .catch((reason) => {
        if (!isAbort(reason)) setError(errorMessage(reason));
      });
    return () => controller.abort();
  }, []);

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
        {error && (
          <div className="p-3">
            <ErrorBanner message={error} />
          </div>
        )}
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
        RiskGraph는 투자 권유나 매매 판단을 제공하지 않습니다. 모든 항목은 분석 기준일까지 공개된 공식 원문에
        근거합니다.
      </footer>
    </div>
  );
}
