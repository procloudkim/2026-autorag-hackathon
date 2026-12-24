import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage, fetchFactCompanies, isAbort, postFacts } from "../api";
import { PledgedTotalPanel } from "../components/AskResult";
import { ErrorBanner, Placeholder, SourceLink, StatusChip } from "../components/Chips";
import { formatCount, isIsoDate } from "../lib/format";
import type { FactCompaniesResponse, FactItem, FactsResponse } from "../types";

const NOT_CONNECTED =
  "공시 표의 값을 저장한 데이터베이스가 연결되지 않았습니다. docs/workspace.md의 안내대로 연결하고 서버를 다시 켜면 숫자를 찾을 수 있습니다.";

const bare = (name: string) => name.replace(/\(주\)|㈜|주식회사|\s/g, "");

function Item({ item, company }: { item: FactItem; company: string }) {
  const path = (item.item ?? "").split(" > ").filter(Boolean);
  const cell = [item.row, item.column].filter(Boolean).join(", ");
  const name = cell || path.pop();
  return (
    <article className="rounded border border-line">
      <header className="px-3 py-2">
        <h3 className="text-base">{name}</h3>
        <p className="text-xs text-muted">{[item.form, ...path].join(", ")}</p>
      </header>
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">공개일</th>
              <th scope="col">공시에 적힌 값</th>
              <th scope="col">원문</th>
            </tr>
          </thead>
          <tbody>
            {item.values.map((value, index) => (
              <tr key={index}>
                <td className="tnum whitespace-nowrap text-ink-2">{value.published_at}</td>
                <td>
                  <span className="tnum font-semibold">{value.value}</span>
                  {value.held && (
                    <span className="ml-2">
                      <StatusChip kind="withheld">값을 확정할 수 없습니다</StatusChip>
                    </span>
                  )}
                  {value.note && <p className="text-xs text-ink-2">{value.note}</p>}
                  {value.named_by_model && (
                    <p className="text-xs text-ink-2">
                      공시를 저장할 때 AI 모델이 이 값의 항목 이름을 표에서 골랐습니다. 원문에서 이름을 확인해 주세요.
                    </p>
                  )}
                  {bare(value.company) !== bare(company) && (
                    <p className="text-xs text-muted">공시에 적힌 기업 이름: {value.company}</p>
                  )}
                </td>
                <td className="whitespace-nowrap">
                  <SourceLink url={value.source_url} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {item.count > item.values.length && (
        <p className="tnum px-3 py-2 text-xs text-ink-2">
          {`찾은 값 ${formatCount(item.count)}개 중 최근 ${item.values.length}개입니다.`}
        </p>
      )}
    </article>
  );
}

export function NumbersResult({ result }: { result: FactsResponse }) {
  return (
    <section className="panel" aria-labelledby="numbers-result-title">
      <div className="panel-head">
        <h2 id="numbers-result-title" className="panel-title">
          찾은 항목
        </h2>
        <span className="tnum text-xs text-muted">
          {result.company}, 기준일 {result.as_of}
        </span>
      </div>
      <div className="flex flex-col gap-3 p-3">
        <p className="text-sm text-ink-2">질문: {result.question}</p>
        {result.pledged_total && <PledgedTotalPanel total={result.pledged_total} company={result.company} alone={false} />}
        {result.items.length > 0 && (
          <p className="text-sm text-ink-2">
            {`질문과 ${result.by_meaning ? "글자나 뜻이" : "글자가"} 가까운 항목부터 다섯 개까지 보여 줍니다. 항목 이름이 질문과 맞는지 먼저 확인해 주세요.`}
            {!result.by_meaning &&
              " 이번에는 글자만 비교했습니다. docs/workspace.md의 안내대로 항목 이름의 벡터를 만들어 두면 뜻도 함께 비교합니다."}
          </p>
        )}
        {result.items.map((item, index) => (
          <Item key={index} item={item} company={result.company} />
        ))}
        {result.status === "not_connected" && <p className="text-sm text-ink-2">{NOT_CONNECTED}</p>}
        {result.status === "ready" && !result.pledged_total && result.items.length === 0 && (
          <p className="text-sm text-ink-2">
            기준일까지 나온 공시 가운데 저장한 것에서 질문과 글자가 겹치는 항목을 찾지 못했습니다. 저장하지 않은
            공시에는 있을 수 있습니다.
          </p>
        )}
      </div>
    </section>
  );
}

export function NumbersTab() {
  const [stored, setStored] = useState<FactCompaniesResponse | null>(null);
  const [company, setCompany] = useState("");
  const [asOf, setAsOf] = useState("");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<FactsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchFactCompanies(controller.signal)
      .then((response) => {
        setStored(response);
        setAsOf(response.companies.reduce((latest, item) => (item.last_day > latest ? item.last_day : latest), ""));
      })
      .catch((reason) => {
        if (!isAbort(reason)) setError(errorMessage(reason));
      });
    return () => {
      controller.abort();
      controllerRef.current?.abort();
    };
  }, []);

  const chosen = stored?.companies.find((item) => item.names.includes(company.trim()));
  const otherNames = chosen?.names.filter((name) => bare(name) !== bare(company)) ?? [];
  const ready = chosen !== undefined && isIsoDate(asOf) && question.trim() !== "";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!chosen || !ready || loading) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await postFacts({ company: company.trim(), as_of: asOf, question: question.trim() }, controller.signal));
    } catch (reason) {
      if (!isAbort(reason)) setError(errorMessage(reason));
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 p-3">
      <h1 className="text-xl">공시에 적힌 숫자 찾기</h1>
      <p className="text-sm text-ink-2">
        저장한 공시의 표에서 질문과 가까운 항목을 찾아 그 값을 보여 줍니다. 값은 공시에 적힌 그대로이며 AI 모델이
        만들지 않습니다. 항목을 찾는 계산은 모두 이 컴퓨터에서 하므로 질문을 외부 서비스로 보내지 않습니다.
      </p>
      {stored?.status === "not_connected" && <div className="panel p-3 text-sm text-ink-2">{NOT_CONNECTED}</div>}
      {stored?.status === "ready" && (
        <form onSubmit={submit} className="panel flex flex-wrap items-end gap-3 p-3" aria-label="숫자 찾기">
          <label className="flex min-w-48 grow basis-48 flex-col gap-1 text-xs font-semibold text-ink-2">
            {`기업 (${formatCount(stored.companies.length)}개)`}
            <input
              className="field h-9"
              list="fact-companies"
              value={company}
              placeholder="기업 이름을 입력하고 목록에서 고르세요"
              onChange={(event) => setCompany(event.target.value)}
            />
          </label>
          <datalist id="fact-companies">
            {stored.companies.flatMap((item) => item.names.map((name) => <option key={name} value={name} />))}
          </datalist>
          <label className="flex flex-col gap-1 text-xs font-semibold text-ink-2">
            분석 기준일
            <input className="field h-9" type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} />
          </label>
          <label className="flex min-w-48 grow-[3] basis-72 flex-col gap-1 text-xs font-semibold text-ink-2">
            질문
            <input
              className="field h-9"
              value={question}
              maxLength={2000}
              placeholder="예: 채무보증금액은 얼마인가요?"
              onChange={(event) => setQuestion(event.target.value)}
            />
          </label>
          <button type="submit" className="btn btn-primary h-9" disabled={!ready || loading}>
            찾기
          </button>
          <p className="tnum w-full text-xs text-muted" role="status">
            {chosen
              ? `이 기업의 공시 ${formatCount(chosen.documents)}건을 저장했습니다. 공개일은 ${chosen.first_day}부터 ${chosen.last_day}까지입니다.${
                  otherNames.length > 0 ? ` 다른 이름으로 낸 공시도 함께 찾습니다: ${otherNames.join(", ")}` : ""
                }`
              : company.trim()
                ? "저장한 공시에 이 이름의 기업이 없습니다. 목록에서 골라 주세요."
                : "기업마다 저장한 공시의 종류와 기간이 다릅니다."}
          </p>
        </form>
      )}
      {error && <ErrorBanner message={error} />}
      {(loading || (!stored && !error)) && (
        <div className="panel">
          <Placeholder rows={4} />
        </div>
      )}
      {result && <NumbersResult result={result} />}
    </div>
  );
}
