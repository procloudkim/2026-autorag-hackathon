import { useEffect, useState } from "react";
import { errorMessage, fetchCases, isAbort } from "../api";
import { ErrorBanner, PatternChip, Placeholder, SourceLink, StatusChip } from "../components/Chips";
import { formatCount } from "../lib/format";
import type { CaseItem, CasesResponse } from "../types";

interface Props {
  onOpenWorkspace: (item: CaseItem) => void;
  onOpenScreener: (item: CaseItem) => void;
}

export function CasesTab({ onOpenWorkspace, onOpenScreener }: Props) {
  const [data, setData] = useState<CasesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchCases(controller.signal)
      .then(setData)
      .catch((reason) => {
        if (!isAbort(reason)) setError(errorMessage(reason));
      });
    return () => controller.abort();
  }, []);

  return (
    <div className="flex flex-col gap-3 p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl">사례 라이브러리</h1>
        {data && <p className="text-sm text-ink-2">{data.notice}</p>}
      </div>
      {error && <ErrorBanner message={error} />}
      {!data && !error && (
        <div className="panel">
          <Placeholder rows={5} />
        </div>
      )}
      <div className="grid gap-3 xl:grid-cols-3">
        {(data?.cases ?? []).map((item) => (
          <article key={item.case_id} className="panel flex flex-col">
            <header className="flex flex-col gap-2 border-b border-line p-3">
              <div className="flex flex-wrap items-center gap-2">
                <StatusChip kind="risk">{item.risk_type}</StatusChip>
                <span className="font-mono text-xs text-muted">{item.case_id}</span>
              </div>
              <h2 className="text-base">
                {item.company} <span className="tnum text-sm font-normal text-muted">{item.stock_code}</span>
              </h2>
              {item.related_companies.length > 0 && (
                <p className="text-xs text-ink-2">관련 기업 {item.related_companies.join(", ")}</p>
              )}
            </header>
            <div className="flex flex-1 flex-col gap-3 p-3">
              <p className="text-sm text-ink-2">{item.summary}</p>
              <div>
                <h3 className="text-xs text-muted">관계 흐름</h3>
                <ol className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                  {item.relation_chain.map((step, index) => (
                    <li key={index} className="inline-flex items-center gap-2">
                      {index > 0 && (
                        <span className="text-muted" aria-hidden="true">
                          →
                        </span>
                      )}
                      <span className="rounded border border-line px-2 py-0.5">{step}</span>
                    </li>
                  ))}
                </ol>
              </div>
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-2 text-sm">
                <dt className="text-xs text-muted">기준일</dt>
                <dd className="tnum">
                  {item.benchmark_as_of} (기준일 이내 문서 {formatCount(item.document_count)}건)
                </dd>
                <dt className="text-xs text-muted">질문</dt>
                <dd>{item.question}</dd>
                <dt className="text-xs text-muted">공시 유형</dt>
                <dd className="flex flex-wrap gap-1">
                  {item.patterns.length === 0 ? (
                    <span className="text-xs text-muted">기준일 이내에 일치한 유형이 없습니다.</span>
                  ) : (
                    item.patterns.map((pattern) => (
                      <PatternChip key={pattern.code} label={pattern.label} count={pattern.count} />
                    ))
                  )}
                </dd>
                <dt className="text-xs text-muted">출처</dt>
                <dd className="flex flex-wrap items-baseline gap-2">
                  <span>{item.source_title}</span>
                  <SourceLink url={item.source_url} />
                </dd>
              </dl>
            </div>
            <footer className="flex flex-wrap gap-2 border-t border-line p-3">
              <button type="button" className="btn btn-primary" onClick={() => onOpenWorkspace(item)}>
                워크스페이스에서 열기
              </button>
              <button type="button" className="btn" onClick={() => onOpenScreener(item)}>
                유사 활동 스크리닝
              </button>
            </footer>
          </article>
        ))}
      </div>
    </div>
  );
}
