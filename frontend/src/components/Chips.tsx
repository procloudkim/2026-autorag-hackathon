import type { ReactNode } from "react";
import { isHttpUrl } from "../lib/format";

export type StatusKind = "fact" | "risk" | "mitigation" | "withheld";

const STATUS_TEXT: Record<StatusKind, string> = {
  fact: "공시 사실",
  risk: "위험 조건",
  mitigation: "반증 및 완화",
  withheld: "판단 유보",
};

export function StatusChip({ kind, children }: { kind: StatusKind; children?: ReactNode }) {
  return <span className={`chip chip-${kind}`}>{children ?? STATUS_TEXT[kind]}</span>;
}

export function PatternChip({ label, count }: { label: string; count?: number }) {
  return (
    <span className="chip chip-pattern">
      {label}
      {typeof count === "number" && <span className="tnum font-semibold">{count}</span>}
    </span>
  );
}

export function ExternalIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d="M4.5 2H2v8h8V7.5M7 2h3v3M10 2 5.5 6.5" stroke="currentColor" strokeWidth="1.2" />
    </svg>
  );
}

export function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d={open ? "M2.5 4.5 6 8l3.5-3.5" : "M4.5 2.5 8 6 4.5 9.5"} stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

export function SourceLink({ url, label = "원문 열기" }: { url: string | undefined | null; label?: string }) {
  if (!isHttpUrl(url)) return null;
  return (
    <a
      className="link inline-flex items-center gap-1 text-xs"
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      onClick={(event) => event.stopPropagation()}
    >
      {label}
      <ExternalIcon />
    </a>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div role="alert" className="panel border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      {message}
    </div>
  );
}

export function Placeholder({ rows = 3 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2 p-3" aria-busy="true" aria-label="불러오는 중">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="placeholder h-4" style={{ width: `${90 - index * 12}%` }} />
      ))}
    </div>
  );
}
