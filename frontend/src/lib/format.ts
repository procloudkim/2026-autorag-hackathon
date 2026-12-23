import type { Pattern, PatternCount, WorkspaceDocument } from "../types";

export const OTHER_LABEL = "정기 및 기타";

export function shortId(value: string | undefined | null, length = 8): string {
  return value ? value.slice(0, length) : "";
}

export function formatCount(value: number | undefined | null): string {
  return typeof value === "number" ? value.toLocaleString("ko-KR") : "0";
}

export function isHttpUrl(url: string | undefined | null): url is string {
  return typeof url === "string" && (url.startsWith("https://") || url.startsWith("http://"));
}

export function isIsoDate(value: string): boolean {
  if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export function truncateHash(hash: string): string {
  return hash.length > 20 ? `${hash.slice(0, 12)}…${hash.slice(-8)}` : hash;
}

// 표의 행마다 줄을 바꿉니다. 서버가 자리를 글자 단위로 세므로 여기서도 글자 단위로 나눕니다.
export function quoteLines(quote: string, lineStarts: number[] = []): string {
  const letters = Array.from(quote);
  for (const start of lineStarts) letters[start - 1] = "\n";
  return letters.join("");
}

export function patternCounts(documents: WorkspaceDocument[]): PatternCount[] {
  const counts = new Map<string, PatternCount>();
  for (const document of documents) {
    for (const pattern of document.patterns) {
      const current = counts.get(pattern.code);
      if (current) current.count += 1;
      else counts.set(pattern.code, { ...pattern, count: 1 });
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, "ko"));
}

export function patternLabels(patterns: Pattern[]): string[] {
  return patterns.length > 0 ? patterns.map((pattern) => pattern.label) : [OTHER_LABEL];
}

export function stanceLabel(stance: string | undefined | null): "fact" | "risk" | "mitigation" {
  const value = (stance ?? "").toLowerCase();
  if (value === "risk") return "risk";
  if (value.startsWith("mitigat") || value === "counter" || value === "refute") return "mitigation";
  return "fact";
}

export function downloadJson(filename: string, data: unknown): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
