import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { isHttpUrl } from "../lib/format";

export type StatusKind = "fact" | "risk" | "mitigation" | "withheld";

const STATUS_TEXT: Record<StatusKind, string> = {
  fact: "공시 사실",
  risk: "위험 조건",
  mitigation: "반증 및 완화",
  withheld: "판단 유보",
};

export const SLOW_NOTE = "분석 서버에서 불러오는 중입니다.";
const SLOW_NOTE_DELAY_MS = 3000;
const PLACEHOLDER_WIDTHS = ["w-[90%]", "w-[78%]", "w-[66%]", "w-[54%]", "w-[42%]", "w-[30%]"];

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

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="panel banner-error flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
    >
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn-small" onClick={onRetry}>
          다시 시도
        </button>
      )}
    </div>
  );
}

// 응답을 기다리는 동안에만 그립니다. 3초가 지나면 기다리는 이유를 한 줄로 알립니다.
export function Placeholder({ rows = 3, quiet = false }: { rows?: number; quiet?: boolean }) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (quiet) return;
    const timer = window.setTimeout(() => setSlow(true), SLOW_NOTE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [quiet]);

  return (
    <div className="flex flex-col gap-2 p-3" aria-busy="true" aria-label="불러오는 중">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className={`placeholder h-4 ${PLACEHOLDER_WIDTHS[index % PLACEHOLDER_WIDTHS.length]}`} />
      ))}
      {slow && (
        <p className="text-xs text-muted" role="status">
          {SLOW_NOTE}
        </p>
      )}
    </div>
  );
}
