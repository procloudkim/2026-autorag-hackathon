// 한 번의 조회가 화면에 보일 수 있는 네 단계입니다.
// 건수와 빈 결과 문구는 200 본문을 받은 "ready"에서만 그립니다.
export type ReadPhase = "idle" | "loading" | "ready" | "error";

export function readPhase(requested: boolean, data: unknown, error: string | null): ReadPhase {
  if (error !== null) return "error";
  if (!requested) return "idle";
  return data === null || data === undefined ? "loading" : "ready";
}
