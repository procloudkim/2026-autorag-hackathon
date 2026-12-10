import type {
  AskRequest,
  AskResponse,
  CasesResponse,
  CompaniesResponse,
  ScreenerResponse,
  WorkspaceResponse,
} from "./types";

export const CONNECTION_ERROR = "서비스에 연결할 수 없습니다. API 실행 상태를 확인하세요.";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function detailText(body: unknown): string | null {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return null;
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, { ...init, headers: { Accept: "application/json", ...init.headers } });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, CONNECTION_ERROR);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    if (init.signal?.aborted) throw new DOMException("aborted", "AbortError");
    body = null;
  }
  if (!response.ok) {
    if (response.status === 422) {
      throw new ApiError(422, "입력값을 확인하세요. 기업과 기준일 형식이 올바른지 살펴봐 주세요.");
    }
    throw new ApiError(response.status, detailText(body) ?? CONNECTION_ERROR);
  }
  if (body === null) throw new ApiError(response.status, CONNECTION_ERROR);
  return body as T;
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

export function fetchCompanies(signal?: AbortSignal): Promise<CompaniesResponse> {
  return request("/api/v1/companies", { signal });
}

export function fetchWorkspace(company: string, asOf: string, signal?: AbortSignal): Promise<WorkspaceResponse> {
  return request(`/api/v1/workspace?${query({ company, as_of: asOf })}`, { signal });
}

export function fetchScreener(
  asOf: string,
  conditions: string[],
  minMatches: number,
  scope: "verified" | "market",
  signal?: AbortSignal,
): Promise<ScreenerResponse> {
  const params = query({ as_of: asOf, conditions: conditions.join(","), min_matches: minMatches, scope });
  return request(`/api/v1/screener?${params}`, { signal });
}

export function fetchCases(signal?: AbortSignal): Promise<CasesResponse> {
  return request("/api/v1/cases", { signal });
}

export function postAsk(payload: AskRequest, signal?: AbortSignal): Promise<AskResponse> {
  return request("/api/v1/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
}

export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : CONNECTION_ERROR;
}
