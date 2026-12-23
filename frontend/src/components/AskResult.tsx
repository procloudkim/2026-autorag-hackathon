import { downloadJson, shortId } from "../lib/format";
import type { AnalysisCard, AskResponse, ModelCall } from "../types";
import { StatusChip } from "./Chips";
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
        onClick={() => downloadJson(`riskgraph-receipt-${shortId(executionId, 12) || "run"}.json`, receipt)}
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
          <span className="font-semibold">{entity}</span>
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
  const claims = card.generated_claims ?? [];
  return (
    <article className="panel flex flex-col gap-3 p-3">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip kind={card.path_kind === "risk" ? "risk" : "fact"}>
            {card.path_kind === "risk" ? "위험 분석 경로" : "출처 경로"}
          </StatusChip>
          <h3 className="text-base">{card.title}</h3>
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
      {claims.length > 0 && (
        <section>
          <h4 className="text-xs text-muted">Qwen이 선택한 원문 인용</h4>
          <ul className="mt-1 flex flex-col gap-2">
            {claims.map((claim, index) => (
              <li key={index}>
                <blockquote className="quote-block">{claim.quote}</blockquote>
                <p className="mt-1 text-xs text-muted" title={claim.evidence_id}>
                  근거 ID <span className="font-mono">{shortId(claim.evidence_id, 16)}</span>
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}

// 200 본문만 받습니다. 판단 유보는 표시 보류 응답이거나 카드 없이 경고만 있는 응답에서 보여요.
export function AskResult({ result, question }: { result: AskResponse; question: string }) {
  const withheld = result.display === "withheld";
  const warnings = result.warnings ?? [];
  const cards = result.cards ?? [];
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
        {warnings.length > 0 && (
          <ul className="flex flex-col gap-1 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        )}
        {judgmentWithheld ? (
          <div className="rounded border border-line bg-canvas px-3 py-3">
            <h3 className="text-base">판단 유보</h3>
            <p className="mt-1 text-sm text-ink-2">{result.withheld_reason ?? "기준일까지 공개된 근거가 충분하지 않습니다."}</p>
          </div>
        ) : cards.length === 0 ? (
          <p className="text-sm text-ink-2">응답에 표시할 경로 카드가 없습니다.</p>
        ) : (
          cards.map((card, index) => <CardView key={index} card={card} />)
        )}
      </div>
    </section>
  );
}
