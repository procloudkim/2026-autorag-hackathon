import { useEffect, useMemo, useRef, useState } from "react";
import { CONNECTION_ERROR, errorMessage, fetchWorkspace, isAbort } from "../api";
import { AskBar } from "../components/AskBar";
import type { AskOutcome } from "../components/AskBar";
import { AskResult } from "../components/AskResult";
import { ErrorBanner, PatternChip, Placeholder, SourceLink } from "../components/Chips";
import { EvidencePanel } from "../components/EvidencePanel";
import { RelationGraph } from "../components/RelationGraph";
import { Timeline } from "../components/Timeline";
import { OTHER_LABEL, formatCount, isIsoDate, patternCounts } from "../lib/format";
import { readPhase } from "../lib/phase";
import type { ReadPhase } from "../lib/phase";
import type { Company, Selection, WorkspaceResponse } from "../types";

interface Props {
  companies: Company[];
  company: string;
  asOf: string;
  question: string;
  onCompanyChange: (name: string) => void;
  onAsOfChange: (value: string) => void;
  onQuestionChange: (value: string) => void;
}

// 조회 한 번의 결과입니다. 어떤 기업과 기준일의 응답인지 함께 보관해 다른 조건의 화면에 섞이지 않게 합니다.
interface Outcome {
  key: string;
  workspace: WorkspaceResponse | null;
  error: string | null;
}

export function ExploreTab(props: Props) {
  const { companies, company, asOf, question } = props;
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [selection, setSelection] = useState<Selection>(null);
  const [askOutcome, setAskOutcome] = useState<AskOutcome | null>(null);
  const [askError, setAskError] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  const requestKey = company && isIsoDate(asOf) ? JSON.stringify([company, asOf, attempt]) : null;

  useEffect(() => {
    if (requestKey === null) return;
    const controller = new AbortController();
    setSelection(null);
    fetchWorkspace(company, asOf, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setOutcome({ key: requestKey, workspace: data, error: null });
      })
      .catch((reason) => {
        if (isAbort(reason) || controller.signal.aborted) return;
        setOutcome({ key: requestKey, workspace: null, error: errorMessage(reason) });
      });
    return () => controller.abort();
  }, [company, asOf, requestKey]);

  useEffect(() => {
    setAskOutcome(null);
    setAskError(null);
  }, [company, asOf]);

  useEffect(() => {
    if (askOutcome) resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [askOutcome]);

  const settled = outcome !== null && outcome.key === requestKey ? outcome : null;
  const workspace = settled?.workspace ?? null;
  const error = settled?.error ?? null;
  const phase = readPhase(requestKey !== null, workspace, error);

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex-1 p-3">
        <ExploreView
          companies={companies}
          company={company}
          asOf={asOf}
          phase={phase}
          workspace={workspace}
          error={error}
          selection={selection}
          onSelect={setSelection}
          onCompanyChange={props.onCompanyChange}
          onAsOfChange={props.onAsOfChange}
          onRetry={() => setAttempt((count) => count + 1)}
        />

        <div ref={resultRef} className="mt-3 flex scroll-mt-16 flex-col gap-3">
          {askError && <ErrorBanner message={askError} />}
          {askOutcome && <AskResult result={askOutcome.response} question={askOutcome.question} />}
        </div>
      </div>
      <AskBar
        company={company}
        asOf={asOf}
        question={question}
        onQuestionChange={props.onQuestionChange}
        onResult={setAskOutcome}
        onError={setAskError}
      />
    </div>
  );
}

interface ViewProps {
  companies: Company[];
  company: string;
  asOf: string;
  phase: ReadPhase;
  workspace: WorkspaceResponse | null;
  error: string | null;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  onCompanyChange: (name: string) => void;
  onAsOfChange: (value: string) => void;
  onRetry: () => void;
}

// 건수, 빈 결과 문구, 판단 유보는 200 본문(ready)에서만 그립니다. 오류와 시간 초과는 안내만 보여요.
export function ExploreView(props: ViewProps) {
  const { companies, company, asOf, phase, selection, onSelect } = props;
  const ready = phase === "ready" ? props.workspace : null;
  const current = companies.find((item) => item.name === company);
  const documents = useMemo(() => ready?.documents ?? [], [ready]);
  const newestFirst = useMemo(() => [...documents].reverse(), [documents]);
  const counts = useMemo(() => patternCounts(documents), [documents]);
  const coverage = ready?.coverage;
  const noEvidence = coverage?.status === "no_evidence";
  const selectedDocumentId = selection?.type === "document" ? selection.documentId : null;
  const selectedEvidenceId = selection?.type === "evidence" ? selection.evidenceId : null;
  const selectDocument = (documentId: string) => onSelect({ type: "document", documentId });

  return (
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
          {phase === "loading" && (
            <section aria-labelledby="coverage-title" className="border-t border-line pt-3">
              <h2 id="coverage-title" className="text-xs font-semibold text-ink-2">
                범위
              </h2>
              <Placeholder rows={2} quiet />
            </section>
          )}
          {ready && coverage && (
            <>
              <section aria-labelledby="coverage-title" className="border-t border-line pt-3">
                <h2 id="coverage-title" className="text-xs font-semibold text-ink-2">
                  범위
                </h2>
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
              {ready.notices.length > 0 && (
                <section aria-labelledby="notice-title" className="border-t border-line pt-3">
                  <h2 id="notice-title" className="text-xs font-semibold text-ink-2">
                    안내
                  </h2>
                  <ul className="mt-1 flex flex-col gap-1 text-xs text-ink-2">
                    {ready.notices.map((notice, index) => (
                      <li key={index}>{notice}</li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-col gap-3">
        {phase === "error" && (
          <ErrorBanner message={props.error ?? CONNECTION_ERROR} onRetry={props.onRetry} />
        )}
        {phase === "idle" && (
          <div className="panel px-3 py-2 text-sm text-ink-2" role="status">
            기업과 분석 기준일을 선택하세요.
          </div>
        )}
        {phase === "loading" && (
          <section className="panel" aria-labelledby="timeline-title">
            <div className="panel-head">
              <h2 id="timeline-title" className="panel-title">
                공시 타임라인
              </h2>
            </div>
            <Placeholder rows={4} />
          </section>
        )}
        {ready && (
          <>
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
                  기준일 {ready.as_of} 이내 {formatCount(documents.length)}건
                </span>
              </div>
              <div className="px-2 pt-1">
                <Timeline
                  documents={documents}
                  asOf={ready.as_of}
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
                              item.patterns.map((pattern) => <PatternChip key={pattern.code} label={pattern.label} />)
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
            </section>
            <RelationGraph
              company={company}
              relations={ready.relations}
              selectedEvidenceId={selectedEvidenceId}
              onSelectEvidence={(evidenceId) => onSelect({ type: "evidence", evidenceId })}
            />
          </>
        )}
      </div>

      {ready && <EvidencePanel workspace={ready} selection={selection} />}
    </div>
  );
}
