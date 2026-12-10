import { useEffect, useMemo, useRef, useState } from "react";
import { errorMessage, fetchWorkspace, isAbort } from "../api";
import { AskBar } from "../components/AskBar";
import { AskResult } from "../components/AskResult";
import { ErrorBanner, PatternChip, Placeholder, SourceLink } from "../components/Chips";
import { EvidencePanel } from "../components/EvidencePanel";
import { RelationGraph } from "../components/RelationGraph";
import { Timeline } from "../components/Timeline";
import { OTHER_LABEL, formatCount, isIsoDate, patternCounts } from "../lib/format";
import type { AskResponse, Company, Selection, WorkspaceResponse } from "../types";

interface Props {
  companies: Company[];
  company: string;
  asOf: string;
  question: string;
  onCompanyChange: (name: string) => void;
  onAsOfChange: (value: string) => void;
  onQuestionChange: (value: string) => void;
}

export function ExploreTab(props: Props) {
  const { companies, company, asOf, question } = props;
  const [workspace, setWorkspace] = useState<WorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [askResult, setAskResult] = useState<AskResponse | null>(null);
  const [askError, setAskError] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!company || !isIsoDate(asOf)) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setSelection(null);
    setWorkspace(null);
    fetchWorkspace(company, asOf, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setWorkspace(data);
        setLoading(false);
      })
      .catch((reason) => {
        if (isAbort(reason) || controller.signal.aborted) return;
        setWorkspace(null);
        setError(errorMessage(reason));
        setLoading(false);
      });
    return () => controller.abort();
  }, [company, asOf]);

  useEffect(() => {
    setAskResult(null);
    setAskError(null);
  }, [company, asOf]);

  useEffect(() => {
    if (askResult) resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [askResult]);

  const current = companies.find((item) => item.name === company);
  const documents = workspace?.documents ?? [];
  const newestFirst = useMemo(() => [...documents].reverse(), [documents]);
  const counts = useMemo(() => patternCounts(documents), [documents]);
  const coverage = workspace?.coverage;
  const noEvidence = coverage?.status === "no_evidence";
  const selectedDocumentId = selection?.type === "document" ? selection.documentId : null;
  const selectedEvidenceId = selection?.type === "evidence" ? selection.evidenceId : null;
  const selectDocument = (documentId: string) => setSelection({ type: "document", documentId });

  return (
    <div className="flex min-h-full flex-col">
      <div className="flex-1 p-3">
        <div className="explore-grid">
          <aside className="panel explore-side" aria-label="분석 조건">
            <div className="flex flex-col gap-3 p-3">
              <div>
                <label htmlFor="company-select" className="text-xs font-semibold text-ink-2">
                  기업
                </label>
                <select
                  id="company-select"
                  className="field mt-1"
                  value={company}
                  onChange={(event) => props.onCompanyChange(event.target.value)}
                >
                  {companies.map((item) => (
                    <option key={item.name} value={item.name}>
                      {item.name}
                    </option>
                  ))}
                </select>
                {current && (
                  <p className="tnum mt-1 text-xs text-muted">
                    {current.stock_code ? `종목코드 ${current.stock_code}, ` : ""}DART {current.dart_corp_code}
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="asof-input" className="text-xs font-semibold text-ink-2">
                  분석 기준일
                </label>
                <input
                  id="asof-input"
                  className="field tnum mt-1"
                  type="date"
                  value={asOf}
                  onChange={(event) => props.onAsOfChange(event.target.value)}
                />
                {current && current.default_as_of !== asOf && (
                  <button
                    type="button"
                    className="link mt-1 text-xs"
                    onClick={() => props.onAsOfChange(current.default_as_of)}
                  >
                    기본 기준일 {current.default_as_of}로 되돌리기
                  </button>
                )}
              </div>
              <section aria-labelledby="coverage-title" className="border-t border-line pt-3">
                <h2 id="coverage-title" className="text-xs font-semibold text-ink-2">
                  범위
                </h2>
                {coverage ? (
                  <dl className="mt-2 grid grid-cols-2 gap-2">
                    {(
                      [
                        ["기준일 이내 문서", coverage.document_count],
                        ["근거", coverage.evidence_count],
                        ["관계", coverage.relation_count],
                        ["공시 추출 관계", coverage.risk_relation_count],
                      ] as const
                    ).map(([label, value]) => (
                      <div key={label} className="rounded border border-line px-2 py-1">
                        <dt className="text-xs text-muted">{label}</dt>
                        <dd className="tnum text-xl font-semibold">{formatCount(value)}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <Placeholder rows={2} />
                )}
              </section>
              <section aria-labelledby="pattern-title" className="border-t border-line pt-3">
                <h2 id="pattern-title" className="text-xs font-semibold text-ink-2">
                  일치한 공시 유형
                </h2>
                <div className="mt-2 flex flex-wrap gap-1">
                  {counts.length === 0 ? (
                    <span className="text-xs text-muted">기준일 이내에 일치한 유형이 없습니다.</span>
                  ) : (
                    counts.map((item) => <PatternChip key={item.code} label={item.label} count={item.count} />)
                  )}
                </div>
              </section>
              {workspace && workspace.notices.length > 0 && (
                <section aria-labelledby="notice-title" className="border-t border-line pt-3">
                  <h2 id="notice-title" className="text-xs font-semibold text-ink-2">
                    안내
                  </h2>
                  <ul className="mt-1 flex flex-col gap-1 text-xs text-ink-2">
                    {workspace.notices.map((notice, index) => (
                      <li key={index}>{notice}</li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
          </aside>

          <div className="flex min-w-0 flex-col gap-3">
            {error && <ErrorBanner message={error} />}
            {noEvidence && (
              <div className="panel px-3 py-2 text-sm text-ink-2" role="status">
                판단 유보. 선택한 기준일까지 공개된 근거가 없습니다.
              </div>
            )}
            <section className="panel" aria-labelledby="timeline-title">
              <div className="panel-head">
                <h2 id="timeline-title" className="panel-title">
                  공시 타임라인
                </h2>
                <span className="tnum text-xs text-muted">
                  기준일 {asOf} 이내 {formatCount(documents.length)}건
                </span>
              </div>
              {loading && !workspace ? (
                <Placeholder rows={4} />
              ) : (
                <>
                  <div className="px-2 pt-1">
                    <Timeline
                      documents={documents}
                      asOf={asOf}
                      selectedId={selectedDocumentId}
                      onSelect={selectDocument}
                    />
                  </div>
                  <div className="max-h-[232px] overflow-auto border-t border-line">
                    <table className="data-table">
                      <caption className="sr-only">기준일 이내 공시 문서 목록, 최신순</caption>
                      <thead>
                        <tr>
                          <th scope="col">공개일</th>
                          <th scope="col">제목</th>
                          <th scope="col">유형</th>
                          <th scope="col">원문</th>
                        </tr>
                      </thead>
                      <tbody>
                        {newestFirst.length === 0 && (
                          <tr>
                            <td colSpan={4} className="text-ink-2">
                              표시할 문서가 없습니다.
                            </td>
                          </tr>
                        )}
                        {newestFirst.map((item) => (
                          <tr
                            key={item.document_id}
                            className={`selectable ${item.document_id === selectedDocumentId ? "is-selected" : ""}`}
                            onClick={() => selectDocument(item.document_id)}
                          >
                            <td className="tnum whitespace-nowrap text-ink-2">{item.published_at}</td>
                            <td>
                              <button
                                type="button"
                                className="text-left"
                                aria-pressed={item.document_id === selectedDocumentId}
                                onClick={() => selectDocument(item.document_id)}
                              >
                                {item.title}
                              </button>
                            </td>
                            <td>
                              <div className="flex flex-wrap gap-1">
                                {item.patterns.length === 0 ? (
                                  <span className="chip chip-fact">{OTHER_LABEL}</span>
                                ) : (
                                  item.patterns.map((pattern) => (
                                    <PatternChip key={pattern.code} label={pattern.label} />
                                  ))
                                )}
                              </div>
                            </td>
                            <td className="whitespace-nowrap">
                              <SourceLink url={item.source_url} label="원문" />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </section>
            <RelationGraph
              company={company}
              relations={workspace?.relations ?? []}
              selectedEvidenceId={selectedEvidenceId}
              onSelectEvidence={(evidenceId) => setSelection({ type: "evidence", evidenceId })}
            />
          </div>

          <EvidencePanel workspace={workspace} selection={selection} />
        </div>

        <div ref={resultRef} className="mt-3 flex scroll-mt-16 flex-col gap-3">
          {askError && <ErrorBanner message={askError} />}
          {askResult && <AskResult result={askResult} />}
        </div>
      </div>
      <AskBar
        company={company}
        asOf={asOf}
        question={question}
        onQuestionChange={props.onQuestionChange}
        onResult={setAskResult}
        onError={setAskError}
      />
    </div>
  );
}
