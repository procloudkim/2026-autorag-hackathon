import { downloadJson, shortId } from "../lib/format";
import { displayLabel } from "../lib/graphLayout";
import type { AnalysisCard, AskResponse, ChosenQuote, ModelCall, PledgedTotal } from "../types";
import { SourceLink, StatusChip } from "./Chips";
import { EvidenceItem } from "./EvidencePanel";

function ReceiptChip({ name, parts }: { name: string; parts: (string | null)[] }) {
  return (
    <span className="chip chip-fact h-auto min-h-5 flex-wrap whitespace-normal py-0.5">
      <span className="font-semibold">{name}</span>
      {parts.filter(Boolean).map((part, index) => (
        <span key={index} className="tnum">
          {part}
        </span>
      ))}
    </span>
  );
}

function callParts(status: string | undefined, call: ModelCall | null | undefined): (string | null)[] {
  return [
    call?.response_model ?? null,
    typeof call?.http_status === "number" ? `HTTP ${call.http_status}` : null,
    typeof call?.elapsed_ms === "number" ? `${Math.round(call.elapsed_ms)} ms` : null,
    status ?? null,
  ];
}

function ReceiptStrip({ result }: { result: AskResponse }) {
  const receipt = result.receipt ?? {};
  const coverage = receipt.coverage ?? {};
  const executionId = receipt.execution?.id;
  const autoragMs = coverage.autorag?.call?.elapsed_ms;
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2">
      <span className="text-xs font-semibold text-ink-2">실행 증빙</span>
      <ReceiptChip
        name="AutoRAG"
        parts={[
          (coverage.autorag?.methods ?? result.summary?.autorag_methods ?? []).join(", ") || null,
          typeof autoragMs === "number" ? `${Math.round(autoragMs)} ms` : null,
          coverage.autorag?.status ?? result.summary?.autorag_status ?? null,
        ]}
      />
      <ReceiptChip name="OpenAI" parts={callParts(coverage.openai?.status, coverage.openai?.call)} />
      <ReceiptChip name="Qwen" parts={callParts(coverage.qwen?.status, coverage.qwen?.call)} />
      {executionId && (
        <span className="text-xs text-muted" title={executionId}>
          실행 ID <span className="font-mono">{executionId}</span>
        </span>
      )}
      <button
        type="button"
        className="btn btn-small ml-auto"
        onClick={() =>
          downloadJson(`riskgraph-receipt-${shortId(executionId, 12) || "run"}.json`, {
            ...receipt,
            pledged_total: result.pledged_total ?? undefined,
          })
        }
      >
        증빙 JSON 저장
      </button>
    </div>
  );
}

function PathLine({ card }: { card: AnalysisCard }) {
  const entities = card.graph_path?.entities ?? [];
  const relations = card.graph_path?.relations ?? [];
  if (entities.length === 0) return null;
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      {entities.map((entity, index) => (
        <span key={index} className="inline-flex items-center gap-2">
          <span className="font-semibold">{displayLabel(entity)}</span>
          {index < entities.length - 1 && (
            <span className="text-xs text-muted">
              → <span className="font-mono">{relations[index] ?? ""}</span> →
            </span>
          )}
        </span>
      ))}
    </p>
  );
}

function CardView({ card }: { card: AnalysisCard }) {
  const citations = card.citations ?? [];
  const mitigations = card.mitigations ?? [];
  return (
    <article className="panel flex flex-col gap-3 p-3">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip kind={card.path_kind === "risk" ? "risk" : "fact"}>
            {card.path_kind === "risk" ? "위험 분석 경로" : "출처 경로"}
          </StatusChip>
          <h3 className="text-base">{card.graph_path?.entities?.map(displayLabel).join(" → ") || card.title}</h3>
        </div>
        <PathLine card={card} />
      </header>
      <p className="text-sm text-ink-2">{card.summary}</p>
      {(card.risk_trigger || card.potential_impact) && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          {card.risk_trigger && (
            <>
              <dt className="text-xs text-muted">위험 조건</dt>
              <dd>{card.risk_trigger}</dd>
            </>
          )}
          {card.potential_impact && (
            <>
              <dt className="text-xs text-muted">조건 충족 시 영향</dt>
              <dd>{card.potential_impact}</dd>
            </>
          )}
        </dl>
      )}
      <section>
        <h4 className="text-xs text-muted">원문 근거</h4>
        <div className="mt-1 rounded border border-line">
          {citations.length === 0 ? (
            <p className="px-3 py-2 text-sm text-ink-2">연결된 원문 근거가 응답에 없습니다.</p>
          ) : (
            citations.map((item) => <EvidenceItem key={item.evidence_id} item={item} />)
          )}
        </div>
      </section>
      <section>
        <h4 className="text-xs text-muted">반증과 완화 근거</h4>
        {mitigations.length === 0 ? (
          <p className="mt-1 text-sm text-ink-2">이 경로에 연결된 완화 근거를 확보하지 못했습니다.</p>
        ) : (
          <div className="mt-1 rounded border border-line">
            {mitigations.map((item) => (
              <EvidenceItem key={item.evidence_id} item={{ ...item, stance: item.stance ?? "mitigation" }} />
            ))}
          </div>
        )}
      </section>
      {card.uncertainty && (
        <section>
          <h4 className="flex items-center gap-2 text-xs text-muted">
            <StatusChip kind="withheld" />
          </h4>
          <p className="mt-1 text-sm text-ink-2">{card.uncertainty}</p>
        </section>
      )}
    </article>
  );
}

// 답을 먼저 읽도록 원문을 관계 카드보다 앞에 둡니다.
function Quotes({ quotes, asOf, byModel }: { quotes: ChosenQuote[]; asOf: string; byModel: boolean }) {
  if (quotes.length === 0) return null;
  return (
    <section className="flex flex-col gap-2 rounded border border-line px-3 py-3">
      <h3 className="text-base">{byModel ? "질문에 맞춰 고른 원문" : "질문과 가까운 원문"}</h3>
      <p className="text-sm text-ink-2">
        {byModel
          ? "아래는 Qwen이 공시에서 고른 부분입니다. 모델이 새로 쓴 문장은 없습니다. 글자가 원문과 같은지는 서버가 확인했지만, 이 부분이 질문의 답으로 맞는지는 원문에서 확인해 주세요."
          : "아래 원문은 모델이 고른 답이 아닙니다. 서버가 공시에서 질문의 글자나 항목 이름과 많이 겹치는 부분을 순서대로 골랐습니다. 이 중에 질문의 답이 없을 수도 있습니다."}
      </p>
      <div className="rounded border border-line">
        {quotes.map((item) => (
          <EvidenceItem
            key={item.evidence_id}
            item={item}
            note={
              item.later_days.length > 0 && (
                <p className="text-sm text-ink-2">
                  이 원문에는 기준일({asOf})보다 뒤인 {item.later_days.join(", ")}이 적혀 있습니다. 기준일에는 예정이던
                  일이며, 실제로 이루어졌는지는 이 원문으로 알 수 없습니다.
                </p>
              )
            }
          />
        ))}
      </div>
    </section>
  );
}

const TOTAL_NOT_SHOWN = {
  undecided:
    '저장한 공시 표에서 이 질문에 맞는 합계를 하나로 정하지 못했습니다. 주로 질문에 규칙이 알아보지 못하는 말이 있을 때 이렇게 표시합니다. 계약 상대방이나 날짜 같은 조건을 빼고 "담보로 맡긴 주식은 모두 몇 주인가요?"라고 물으면 표 전체의 합계를 찾습니다.',
  // shortcut: names the only four stored reports, change it when more are collected
  not_stored:
    "기준일까지 나온 공시 가운데 이 기업 주식의 담보 합계가 적힌 보고서를 저장하지 않았습니다. 담보로 맡긴 주식이 없다는 뜻은 아닙니다. 지금은 영풍제지와 대양금속 주식에 관한 보고서 네 건에서만 합계를 찾을 수 있습니다. 둘 중 하나를 고르고 기준일을 2023-08-31로 두면 합계를 볼 수 있습니다.",
  not_connected:
    "공시 표의 값을 저장한 데이터베이스가 연결되지 않아 합계를 확인하지 못했습니다. docs/workspace.md의 안내대로 연결하고 서버를 다시 켜면 합계를 볼 수 있습니다.",
};

export function PledgedTotalPanel({ total, company, alone }: { total: PledgedTotal; company: string; alone: boolean }) {
  if (total.status !== "answered") {
    return (
      <section className="rounded border border-line bg-canvas px-3 py-3">
        <h3 className="text-base">담보 주식 합계</h3>
        <p className="mt-1 text-sm text-ink-2">
          {total.status === "not_collected"
            ? `${total.until}까지 나온 대량보유 보고서만 저장했습니다. 그 뒤에 나온 보고서를 확인할 수 없어 합계를 답하지 않습니다. 기준일을 ${total.until}이나 그 이전으로 바꿔 다시 질문해 주세요.`
            : TOTAL_NOT_SHOWN[total.status]}
        </p>
      </section>
    );
  }
  const matches = total.decision === "supported";
  const check = matches
    ? `계약 ${total.contracts}건의 주식 수를 더한 값과 같습니다.`
    : total.row_sum
      ? `계약 ${total.contracts}건의 주식 수를 더하면 ${total.row_sum}주여서 적힌 합계와 다릅니다. 어느 숫자가 맞는지는 판단하지 않았습니다. 원문의 "보유주식등에 관한 계약" 표에서 확인해 주세요.`
      : "표에서 확인하지 못한 행이 있어, 계약별 주식 수를 더한 값과 비교하지 않았습니다.";
  return (
    <section className="flex flex-col gap-2 rounded border border-line px-3 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-base">담보 주식 합계</h3>
        <StatusChip kind={matches ? "fact" : "risk"}>
          {matches ? "계약별 합과 일치" : total.row_sum ? "계약별 합과 다름" : "합산하지 못함"}
        </StatusChip>
      </div>
      <p className="tnum text-2xl font-semibold">{total.value}주</p>
      <p className="text-sm text-ink-2">
        {`${total.holder}의 보고서에 적힌 ${company} 주식의 담보 합계입니다. ${check}`}
      </p>
      <p className="text-sm text-ink-2">
        검색이나 AI 모델을 거치지 않고, 저장한 공시 표에서 읽은 값입니다. 다른 보고자가 신고한 담보나 이 보고서를 낸 뒤에
        맺은 계약은 들어 있지 않습니다.
        {alone && " 아래의 판단 유보는 이 합계에는 해당하지 않습니다."}
      </p>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        <span>{total.title}</span>
        <span className="tnum">공개일 {total.published_at}</span>
        <SourceLink url={total.source_url} />
      </p>
    </section>
  );
}

const OUTAGES = ["unavailable", "inconsistent_lineage"];

function withheldNote(result: AskResponse): string {
  if (result.withheld_reason) return result.withheld_reason;
  if (OUTAGES.includes(result.summary?.autorag_status) || OUTAGES.includes(result.summary?.graph_status)) {
    const missing = result.closest?.length ? "기업 사이의 관계를" : "관계와 인용을";
    return `검색이나 그래프 조회 결과를 확인하지 못해 ${missing} 표시하지 않았습니다. 공시에 근거가 없다는 뜻은 아닙니다. 검색 서버(AutoRAG)와 그래프 DB(Neo4j)를 확인한 뒤 다시 질문해 주세요.`;
  }
  return result.pledged_total?.status === "answered"
    ? "기업 사이의 관계는 기준일까지 공개된 근거로 확인하지 못했습니다."
    : "기준일까지 공개된 근거가 충분하지 않습니다.";
}

// 200 본문만 받습니다. 판단 유보는 표시 보류 응답이거나 카드 없이 경고만 있는 응답에서 보여요.
export function AskResult({ result, question }: { result: AskResponse; question: string }) {
  const withheld = result.display === "withheld";
  const warnings = result.warnings ?? [];
  const cards = result.cards ?? [];
  const selected = result.selected ?? [];
  const judgmentWithheld = withheld || (cards.length === 0 && warnings.length > 0);
  return (
    <section className="panel" aria-labelledby="ask-result-title">
      <div className="panel-head">
        <h2 id="ask-result-title" className="panel-title">
          근거 분석 결과
        </h2>
        <span className="tnum text-xs text-muted">
          {result.company}, 기준일 {result.as_of}
        </span>
      </div>
      {!withheld && <ReceiptStrip result={result} />}
      <div className="flex flex-col gap-3 p-3">
        <p className="text-sm text-ink-2">질문: {question}</p>
        {result.filing_words && result.filing_words.length > 0 && (
          <p className="text-sm text-ink-2">
            질문에 나온 말을 공시에서 쓰는 이름으로도 찾았습니다. 함께 찾은 이름: {result.filing_words.join(", ")}
          </p>
        )}
        {result.pledged_total && (
          <PledgedTotalPanel total={result.pledged_total} company={result.company} alone={judgmentWithheld} />
        )}
        <Quotes quotes={selected} asOf={result.as_of} byModel />
        {warnings.length > 0 && (
          <ul className="flex flex-col gap-1 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        )}
        {judgmentWithheld && (
          <div className="rounded border border-line bg-canvas px-3 py-3">
            <h3 className="text-base">판단 유보</h3>
            <p className="mt-1 text-sm text-ink-2">{withheldNote(result)}</p>
          </div>
        )}
        {selected.length === 0 && <Quotes quotes={result.closest ?? []} asOf={result.as_of} byModel={false} />}
        {!judgmentWithheld &&
          (cards.length === 0 ? (
            <p className="text-sm text-ink-2">응답에 표시할 경로 카드가 없습니다.</p>
          ) : (
            cards.map((card, index) => <CardView key={index} card={card} />)
          ))}
      </div>
    </section>
  );
}
