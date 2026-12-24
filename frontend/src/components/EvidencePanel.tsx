import type { ReactNode } from "react";
import { quoteLines, stanceLabel, truncateHash } from "../lib/format";
import type { Evidence, Selection, WorkspaceResponse } from "../types";
import { SourceLink, StatusChip } from "./Chips";

export function EvidenceItem({ item, compact = false, note }: { item: Evidence; compact?: boolean; note?: ReactNode }) {
  return (
    <article className="flex flex-col gap-2 border-b border-line px-3 py-3 last:border-b-0">
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip kind={stanceLabel(item.stance)} />
        <span className="tnum text-xs text-muted">공개일 {item.published_at}</span>
      </div>
      {!compact && <h3 className="text-sm">{item.title}</h3>}
      {item.location && (
        <p className="text-xs text-ink-2">
          위치 {item.location}
          {item.page ? <span className="tnum"> (p.{item.page})</span> : null}
        </p>
      )}
      {item.names_above && <p className="text-xs text-ink-2">표의 제목과 열, 항목 이름: {item.names_above.join(", ")}</p>}
      <blockquote className="quote-block">{quoteLines(item.quote, item.line_starts)}</blockquote>
      {item.quote.includes("****") && (
        <p className="text-xs text-ink-2">생년월일과 전화번호로 보이는 숫자는 별표로 가렸습니다. 공시 원문에는 그대로 있습니다.</p>
      )}
      {note}
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs text-ink-2">
        {item.source_span && (
          <>
            <dt className="text-muted">문자 구간</dt>
            <dd className="tnum font-mono">
              [{item.source_span[0]}, {item.source_span[1]})
            </dd>
          </>
        )}
        {item.source_sha256 && (
          <>
            <dt className="text-muted">원문 SHA-256</dt>
            <dd className="font-mono" title={item.source_sha256}>
              {truncateHash(item.source_sha256)}
            </dd>
          </>
        )}
      </dl>
      <SourceLink url={item.source_url} />
    </article>
  );
}

export function EvidencePanel({ workspace, selection }: { workspace: WorkspaceResponse | null; selection: Selection }) {
  let heading = "선택한 항목 없음";
  let items: Evidence[] = [];
  if (workspace && selection?.type === "document") {
    const selected = workspace.documents.find((item) => item.document_id === selection.documentId);
    if (selected) {
      heading = selected.title;
      items = selected.evidence_ids.flatMap((id) => (workspace.evidence[id] ? [workspace.evidence[id]] : []));
    }
  } else if (workspace && selection?.type === "evidence") {
    const selected = workspace.evidence[selection.evidenceId];
    if (selected) {
      heading = selected.title;
      items = [selected];
    }
  }
  return (
    <aside className="panel explore-side explore-evidence" aria-labelledby="evidence-title">
      <div className="panel-head">
        <h2 id="evidence-title" className="panel-title">
          근거 패널
        </h2>
        {items.length > 0 && <span className="tnum text-xs text-muted">근거 {items.length}건</span>}
      </div>
      {selection === null || !workspace ? (
        <div className="flex flex-col gap-2 px-3 py-6 text-sm text-ink-2">
          <p className="font-semibold text-ink">원문 근거를 여기에서 확인합니다.</p>
          <p>타임라인의 점이나 표의 행을 선택하면 그 문서의 근거가 모두 열립니다.</p>
          <p>관계 그래프의 연결선을 선택하면 그 관계를 뒷받침하는 원문 한 건이 열립니다.</p>
          <p className="text-xs text-muted">인용문은 원문 그대로이며 문자 구간과 해시로 대조할 수 있어요.</p>
        </div>
      ) : items.length === 0 ? (
        <p className="px-3 py-6 text-sm text-ink-2">
          선택한 항목에 연결된 인용 가능한 근거가 스냅샷에 없습니다.
        </p>
      ) : (
        <>
          <p className="border-b border-line bg-canvas px-3 py-2 text-xs text-ink-2">{heading}</p>
          {items.map((item) => (
            <EvidenceItem key={item.evidence_id} item={item} compact={selection.type === "document"} />
          ))}
        </>
      )}
    </aside>
  );
}
