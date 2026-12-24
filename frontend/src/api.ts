import { isIsoDate } from "./lib/format";
import type {
  AskRequest,
  AskResponse,
  CasesResponse,
  CompaniesResponse,
  FactCompaniesResponse,
  FactsResponse,
  ScreenerResponse,
  WorkspaceResponse,
} from "./types";

export const CONNECTION_ERROR = "분석 서버에 연결할 수 없습니다. 잠시 후 다시 시도하세요.";
export const INPUT_ERROR = "입력값을 확인하세요. 기업과 기준일 형식이 올바른지 살펴봐 주세요.";
export const DEADLINE_ERROR = "분석 서버 응답이 늦어지고 있습니다. 잠시 후 다시 시도하세요.";

const ASK_PATH = "/api/v1/ask";
const RESULT_PATH = "/api/v1/result";
const READ_DEADLINE_MS = 60_000;
const ASK_DEADLINE_MS = 300_000;
const MIN_RETRY_MS = 500;
const MAX_RETRY_MS = 5000;
const DEFAULT_RETRY_MS = 1000;
// 대기 중 재요청이 이 횟수만큼 연속으로 끊기면 포기합니다. 응답을 받으면 다시 셉니다.
const MAX_POLL_FAILURES = 3;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// 대기와 시계를 바꿔 끼울 수 있어 테스트가 실제 시간을 쓰지 않습니다.
export interface RequestOptions {
  fetch?: typeof fetch;
  sleep?: (ms: number, signal?: AbortSignal | null) => Promise<void>;
  now?: () => number;
}

function abortError(): DOMException {
  return new DOMException("aborted", "AbortError");
}

export function abortableSleep(ms: number, signal?: AbortSignal | null): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(abortError());
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      reject(abortError());
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function detailText(body: unknown): string | null {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim() !== "") return detail;
  }
  return null;
}

function retryDelay(body: unknown): number {
  const value = body && typeof body === "object" ? (body as { retry_after_ms?: unknown }).retry_after_ms : undefined;
  if (typeof value !== "number" || !Number.isFinite(value)) return DEFAULT_RETRY_MS;
  return Math.min(Math.max(Math.round(value), MIN_RETRY_MS), MAX_RETRY_MS);
}

function ticketId(body: unknown): string | null {
  const id = body && typeof body === "object" ? (body as { id?: unknown }).id : undefined;
  return typeof id === "string" && id !== "" ? id : null;
}

interface Reply {
  status: number;
  body: unknown;
}

// 요청 한 번을 보내고 200과 202만 돌려줍니다. 그 밖의 응답은 ApiError로 바꿔요.
async function exchange(url: string, init: RequestInit, send: typeof fetch): Promise<Reply> {
  let response: Response;
  try {
    response = await send(url, { ...init, headers: { Accept: "application/json", ...init.headers } });
  } catch (error) {
    if (isAbort(error) || init.signal?.aborted) throw abortError();
    throw new ApiError(0, CONNECTION_ERROR);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    if (init.signal?.aborted) throw abortError();
    body = null;
  }
  if (response.status === 202) return { status: 202, body };
  if (!response.ok) {
    const fallback = response.status === 422 ? INPUT_ERROR : CONNECTION_ERROR;
    throw new ApiError(response.status, detailText(body) ?? fallback);
  }
  if (body === null) throw new ApiError(response.status, CONNECTION_ERROR);
  return { status: response.status, body };
}

// 202를 받았을 때 다음에 보낼 요청을 정합니다. 조회는 같은 GET을, 질문은 결과 경로를 씁니다.
function followUp(url: string, init: RequestInit, body: unknown): { url: string; init: RequestInit } {
  const method = (init.method ?? "GET").toUpperCase();
  if (method === "GET") return { url, init };
  const id = ticketId(body);
  if (method === "POST" && url === ASK_PATH && id !== null) {
    return {
      url: RESULT_PATH,
      init: {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
        signal: init.signal,
      },
    };
  }
  throw new ApiError(502, CONNECTION_ERROR);
}

export async function request<T>(url: string, init: RequestInit = {}, options: RequestOptions = {}): Promise<T> {
  const send = options.fetch ?? fetch;
  const sleep = options.sleep ?? abortableSleep;
  const now = options.now ?? Date.now;
  const limit = url === ASK_PATH && init.method?.toUpperCase() === "POST" ? ASK_DEADLINE_MS : READ_DEADLINE_MS;
  const deadline = now() + limit;
  const timeout = new AbortController();
  const signal = init.signal ? AbortSignal.any([init.signal, timeout.signal]) : timeout.signal;
  const timer = setTimeout(() => timeout.abort(), limit);

  function remaining() {
    if (init.signal?.aborted) throw abortError();
    const ms = deadline - now();
    if (timeout.signal.aborted || ms <= 0) throw new ApiError(504, DEADLINE_ERROR);
    return ms;
  }

  try {
    remaining();
    let reply = await exchange(url, { ...init, signal }, send);
    let failures = 0;
    // 접수한 질문은 결과만 조회합니다. 첫 요청과 본문 수신도 같은 기한을 적용합니다.
    if (reply.status === 202) {
      const next = followUp(url, { ...init, signal }, reply.body);
      while (reply.status === 202) {
        await sleep(Math.min(retryDelay(reply.body), remaining()), signal);
        remaining();
        try {
          reply = await exchange(next.url, next.init, send);
          failures = 0;
        } catch (error) {
          if (!isConnectionLoss(error) || ++failures >= MAX_POLL_FAILURES) throw error;
        }
      }
    }
    remaining();
    return reply.body as T;
  } catch (error) {
    remaining();
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

// fetch 자체가 실패한 경우만 해당합니다. 서버가 돌려준 오류 응답과 취소는 포함하지 않아요.
function isConnectionLoss(error: unknown): boolean {
  return error instanceof ApiError && error.status === 0;
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

export async function fetchCompanies(signal?: AbortSignal, options?: RequestOptions): Promise<CompaniesResponse> {
  const response = await request<CompaniesResponse>("/api/v1/companies", { signal }, options);
  const { snapshot, companies } = response;
  if (
    typeof snapshot?.run_id !== "string" || !snapshot.run_id.trim() ||
    !Number.isSafeInteger(snapshot.document_count) || snapshot.document_count < 0 ||
    !Array.isArray(companies) || !companies.length ||
    !companies.every((item) =>
      typeof item?.name === "string" && item.name.trim() &&
      typeof item.default_as_of === "string" && isIsoDate(item.default_as_of) &&
      (item.default_question == null || typeof item.default_question === "string")
    )
  ) {
    throw new ApiError(502, "기업 목록을 확인할 수 없습니다. 잠시 후 다시 시도하세요.");
  }
  return response;
}

export function fetchWorkspace(
  company: string,
  asOf: string,
  signal?: AbortSignal,
  options?: RequestOptions,
): Promise<WorkspaceResponse> {
  return request(`/api/v1/workspace?${query({ company, as_of: asOf })}`, { signal }, options);
}

export function fetchScreener(
  asOf: string,
  conditions: string[],
  minMatches: number,
  scope: "verified" | "market",
  signal?: AbortSignal,
  options?: RequestOptions,
): Promise<ScreenerResponse> {
  const params = query({ as_of: asOf, conditions: conditions.join(","), min_matches: minMatches, scope });
  return request(`/api/v1/screener?${params}`, { signal }, options);
}

export function fetchCases(signal?: AbortSignal, options?: RequestOptions): Promise<CasesResponse> {
  return request("/api/v1/cases", { signal }, options);
}

function post<T>(path: string, payload: AskRequest, signal?: AbortSignal, options?: RequestOptions): Promise<T> {
  return request(
    path,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    },
    options,
  );
}

export function postAsk(payload: AskRequest, signal?: AbortSignal, options?: RequestOptions): Promise<AskResponse> {
  return post(ASK_PATH, payload, signal, options);
}

export function fetchFactCompanies(signal?: AbortSignal, options?: RequestOptions): Promise<FactCompaniesResponse> {
  return request("/api/v1/facts/companies", { signal }, options);
}

export function postFacts(payload: AskRequest, signal?: AbortSignal, options?: RequestOptions): Promise<FactsResponse> {
  return post("/api/v1/facts", payload, signal, options);
}

export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : CONNECTION_ERROR;
}
