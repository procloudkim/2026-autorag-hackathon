import { Fragment, useEffect, useState } from "react";
import { errorMessage, fetchScreener, isAbort } from "../api";
import { ChevronIcon, ErrorBanner, PatternChip, Placeholder, SourceLink } from "../components/Chips";
import { formatCount, isIsoDate, shortId } from "../lib/format";
import type { ScreenerResponse } from "../types";

interface Props {
  initialAsOf: string;
  initialConditions: string[];
  onOpenCompany: (company: string, asOf: string) => void;
}

export function ScreenerTab({ initialAsOf, initialConditions, onOpenCompany }: Props) {
  const [asOf, setAsOf] = useState(initialAsOf);
  const [selected, setSelected] = useState<string[]>(initialConditions);
  const [minMatches, setMinMatches] = useState(1);
  const [data, setData] = useState<ScreenerResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    if (!isIsoDate(asOf)) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchScreener(asOf, selected, minMatches, controller.signal)
      .then((response) => {
        setData(response);
        setLoading(false);
      })
      .catch((reason) => {
        if (isAbort(reason)) return;
        setError(errorMessage(reason));
        setLoading(false);
      });
    return () => controller.abort();
  }, [asOf, selected, minMatches]);

  const toggle = (code: string) =>
    setSelected((codes) => (codes.includes(code) ? codes.filter((item) => item !== code) : [...codes, code]));

  return (
    <div className="flex flex-col gap-3 p-3">
      <section className="panel" aria-labelledby="screener-filter-title">
        <div className="panel-head">
          <h2 id="screener-filter-title" className="panel-title">
            공시 활동 스크리너
          </h2>
          {data && (
            <span className="tnum text-xs text-muted">
              분석 대상 기업 {formatCount(data.universe.company_count)}개, 기준일 이내 문서{" "}
              {formatCount(data.universe.document_count)}건, 스냅샷 {shortId(data.snapshot.run_id)}
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-4 p-3">
          <div>
            <label htmlFor="screener-asof" className="text-xs font-semibold text-ink-2">
              분석 기준일
            </label>
            <input
              id="screener-asof"
              type="date"
              className="field tnum mt-1 w-40"
              value={asOf}
              onChange={(event) => setAsOf(event.target.value)}
            />
          </div>
          <div>
            <label htmlFor="screener-min" className="text-xs font-semibold text-ink-2">
              최소 일치 수
            </label>
            <select
              id="screener-min"
              className="field tnum mt-1 w-24"
              value={minMatches}
              onChange={(event) => setMinMatches(Number(event.target.value))}
            >
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </div>
          <fieldset className="min-w-0 flex-1">
            <legend className="text-xs font-semibold text-ink-2">
              조건 (선택하지 않으면 전체 유형을 봅니다)
            </legend>
            <div className="mt-1 flex flex-wrap gap-1">
              {(data?.patterns ?? []).map((pattern) => {
                const active = selected.includes(pattern.code);
                return (
                  <button
                    key={pattern.code}
                    type="button"
                    className={`btn btn-small ${active ? "btn-primary" : ""}`}
                    aria-pressed={active}
                    title={pattern.description}
                    onClick={() => toggle(pattern.code)}
                  >
                    {pattern.label}
                  </button>
                );
              })}
              {selected.length > 0 && (
                <button type="button" className="link ml-2 text-xs" onClick={() => setSelected([])}>
                  선택 해제
                </button>
              )}
            </div>
          </fieldset>
        </div>
        {data && <p className="border-t border-line bg-canvas px-3 py-2 text-sm text-ink">{data.disclaimer}</p>}
      </section>

      {error && <ErrorBanner message={error} />}

      <section className="panel overflow-auto" aria-labelledby="screener-result-title">
        <div className="panel-head">
          <h2 id="screener-result-title" className="panel-title">
            일치 기업
          </h2>
          {data && <span className="tnum text-xs text-muted">{formatCount(data.rows.length)}개</span>}
        </div>
        {loading && !data ? (
          <Placeholder rows={4} />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">기업</th>
                <th scope="col">일치 조건 수</th>
                <th scope="col">일치 조건</th>
                <th scope="col">최근 일치일</th>
                <th scope="col">문서 수</th>
                <th scope="col">
                  <span className="sr-only">동작</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {(data?.rows ?? []).length === 0 && (
                <tr>
                  <td colSpan={6} className="text-ink-2">
                    선택한 조건과 기준일에 일치하는 기업이 없습니다.
                  </td>
                </tr>
              )}
              {(data?.rows ?? []).map((row) => {
                const open = expanded === row.company;
                return (
                  <Fragment key={row.company}>
                    <tr className={open ? "is-selected" : ""}>
                      <td>
                        <button
                          type="button"
                          className="inline-flex items-center gap-2 text-left font-semibold"
                          aria-expanded={open}
                          onClick={() => setExpanded(open ? null : row.company)}
                        >
                          <ChevronIcon open={open} />
                          {row.company}
                        </button>
                        <div className="tnum pl-5 text-xs text-muted">DART {row.dart_corp_code}</div>
                      </td>
                      <td className="tnum font-semibold">{row.matched_count}</td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {row.matched.map((match) => (
                            <PatternChip key={match.code} label={match.label} count={match.count} />
                          ))}
                        </div>
                      </td>
                      <td className="tnum whitespace-nowrap text-ink-2">{row.latest_matched_at ?? ""}</td>
                      <td className="tnum">{formatCount(row.document_count)}</td>
                      <td className="whitespace-nowrap text-right">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => onOpenCompany(row.company, data?.as_of ?? asOf)}
                        >
                          기업 탐색에서 열기
                        </button>
                      </td>
                    </tr>
                    {open && (
                      <tr>
                        <td colSpan={6} className="bg-canvas">
                          <div className="grid gap-3 md:grid-cols-2">
                            {row.matched.map((match) => (
                              <div key={match.code}>
                                <p className="text-xs font-semibold text-ink-2">
                                  {match.label} <span className="tnum">{match.count}건</span>
                                </p>
                                <ul className="mt-1 flex flex-col gap-1">
                                  {match.documents.map((item) => (
                                    <li key={item.document_id} className="flex flex-wrap items-baseline gap-2 text-xs">
                                      <span className="tnum text-muted">{item.published_at}</span>
                                      <span>{item.title}</span>
                                      <SourceLink url={item.source_url} label="원문" />
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      {data && data.insufficient.length > 0 && (
        <section className="panel" aria-labelledby="insufficient-title">
          <div className="panel-head">
            <h2 id="insufficient-title" className="panel-title">
              기준일 이내 문서 없음 (안전을 뜻하지 않습니다)
            </h2>
            <span className="tnum text-xs text-muted">{formatCount(data.insufficient.length)}개</span>
          </div>
          <ul className="flex flex-wrap gap-2 p-3">
            {data.insufficient.map((item) => (
              <li key={item.company} className="chip chip-withheld h-6">
                {item.company}
                <span className="tnum text-muted">DART {item.dart_corp_code}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
