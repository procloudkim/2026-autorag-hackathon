import { describe, expect, it, vi } from "vitest";
import {
  ApiError,
  CONNECTION_ERROR,
  DEADLINE_ERROR,
  INPUT_ERROR,
  abortableSleep,
  fetchCompanies,
  fetchScreener,
  fetchWorkspace,
  isAbort,
  postAsk,
  request,
} from "./api";
import type { RequestOptions } from "./api";

const TICKET = "0b0e6c1e-6f0a-4a57-9a7b-0d5f3a1c2e4f";

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

interface Call {
  url: string;
  init: RequestInit;
}

// 응답을 순서대로 돌려주는 대역 fetch입니다. 마지막 응답은 계속 반복해요.
function fakeFetch(responses: (() => Response | Promise<Response>)[]) {
  const calls: Call[] = [];
  const fetchStub = (async (url: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} });
    const index = Math.min(calls.length - 1, responses.length - 1);
    return responses[index]();
  }) as typeof fetch;
  return { calls, fetch: fetchStub };
}

// 기다린 만큼만 시간이 흐르는 대역 시계입니다.
function fakeClock() {
  let current = 1_000_000;
  const waits: number[] = [];
  const options: Pick<RequestOptions, "sleep" | "now"> = {
    now: () => current,
    sleep: async (ms, signal) => {
      if (signal?.aborted) throw new DOMException("aborted", "AbortError");
      waits.push(ms);
      current += ms;
    },
  };
  return { waits, options };
}

// 실패해야 하는 요청의 오류를 돌려줍니다. 성공하면 테스트가 실패해요.
async function failureOf(outcome: Promise<unknown>): Promise<ApiError> {
  try {
    await outcome;
  } catch (error) {
    return error as ApiError;
  }
  throw new Error("요청이 실패하지 않았습니다.");
}

const pending = (retryAfterMs: unknown, id = "r.rev.key") => () =>
  jsonResponse(202, { id, status: "pending", retry_after_ms: retryAfterMs });

describe("200 응답", () => {
  it("기업 목록이나 첫 화면에 필요한 값이 없으면 재시도할 수 있는 오류를 돌려준다", async () => {
    const snapshot = { run_id: "run", document_count: 2 };
    const company = { name: "신라젠", default_as_of: "2019-07-10" };
    for (const body of [
      { snapshot, companies: [] },
      { snapshot },
      { companies: [company] },
      { snapshot, companies: [company, null] },
      { snapshot, companies: [{ ...company, name: " " }] },
      { snapshot, companies: [{ ...company, default_as_of: "2019-02-30" }] },
    ]) {
      const stub = fakeFetch([() => jsonResponse(200, body)]);
      await expect(fetchCompanies(undefined, stub)).rejects.toBeInstanceOf(ApiError);
    }
    const valid = { snapshot, companies: [company] };
    const stub = fakeFetch([() => jsonResponse(200, valid)]);
    await expect(fetchCompanies(undefined, stub)).resolves.toEqual(valid);
  });

  it("본문을 그대로 돌려주고 fetch를 한 번만 호출한다", async () => {
    const body = { snapshot: { run_id: "run" }, companies: [] };
    const stub = fakeFetch([() => jsonResponse(200, body)]);
    const clock = fakeClock();
    const controller = new AbortController();

    const result = await request("/api/v1/companies", { signal: controller.signal }, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(body);
    expect(stub.calls).toEqual([
      { url: "/api/v1/companies", init: { signal: expect.any(AbortSignal), headers: { Accept: "application/json" } } },
    ]);
    expect(clock.waits).toEqual([]);
  });

  it("로컬과 같은 조회 주소와 질문 요청을 만든다", async () => {
    const stub = fakeFetch([() => jsonResponse(200, {})]);
    const options = { fetch: stub.fetch };

    await fetchWorkspace("신라젠", "2019-03-21", undefined, options);
    await fetchScreener("2023-08-31", ["cb", "bw"], 2, "market", undefined, options);
    await fetchScreener("2023-08-31", [], 1, "verified", undefined, options);
    await postAsk({ company: "신라젠", as_of: "2019-03-21", question: "질문" }, undefined, options);

    expect(stub.calls.map((call) => call.url)).toEqual([
      `/api/v1/workspace?company=${encodeURIComponent("신라젠")}&as_of=2019-03-21`,
      "/api/v1/screener?as_of=2023-08-31&conditions=cb%2Cbw&min_matches=2&scope=market",
      "/api/v1/screener?as_of=2023-08-31&min_matches=1&scope=verified",
      "/api/v1/ask",
    ]);
    expect(stub.calls[3].init).toEqual({
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ company: "신라젠", as_of: "2019-03-21", question: "질문" }),
      signal: expect.any(AbortSignal),
    });
  });
});

describe("조회의 202 응답", () => {
  it("본문이 멈춰도 기한이 되면 수신을 중단하고 504를 돌려준다", async () => {
    vi.useFakeTimers();
    try {
      let stopped = false;
      const fetch: typeof globalThis.fetch = async (_, init) => {
        const response = new Response();
        response.json = () => new Promise((_, reject) => {
          init?.signal?.addEventListener("abort", () => {
            stopped = true;
            reject(new DOMException("aborted", "AbortError"));
          });
        });
        return response;
      };
      const failure = failureOf(request("/api/v1/cases", {}, { fetch }));
      await vi.advanceTimersByTimeAsync(60_000);
      expect(stopped).toBe(true);
      expect(await failure).toMatchObject({ status: 504, message: DEADLINE_ERROR });
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });

  it.each([["GET", 60_000], ["POST", 300_000]] as const)(
    "%s 첫 응답이나 결과가 전체 기한에 도달하면 성공 본문도 거절한다",
    async (method, limit) => {
      for (const queued of [false, true]) {
        let elapsed = 0;
        const late = () => {
          elapsed += limit;
          return jsonResponse(200, { ok: true });
        };
        const stub = fakeFetch(queued ? [pending(1000, TICKET), late] : [late]);
        const url = method === "GET" ? "/api/v1/cases" : "/api/v1/ask";
        await expect(request(url, { method }, {
          fetch: stub.fetch, now: () => elapsed, sleep: async (ms) => { elapsed += ms; },
        })).rejects.toMatchObject({ status: 504, message: DEADLINE_ERROR });
        expect(stub.calls).toHaveLength(queued ? 2 : 1);
      }
    },
  );

  it("같은 GET을 다시 보내 200 본문을 받는다", async () => {
    const body = { company: "신라젠", as_of: "2019-03-21" };
    const stub = fakeFetch([pending(800), pending(800), () => jsonResponse(200, body)]);
    const clock = fakeClock();
    const url = "/api/v1/workspace?company=a&as_of=2019-03-21";

    const result = await request(url, {}, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(body);
    expect(stub.calls.map((call) => call.url)).toEqual([url, url, url]);
    expect(stub.calls.every((call) => call.init.method === undefined && call.init.body === undefined)).toBe(true);
    expect(clock.waits).toEqual([800, 800]);
  });

  it("retry_after_ms를 500에서 5000 사이로 맞추고 값이 없으면 1000을 쓴다", async () => {
    const stub = fakeFetch([
      pending(10),
      pending(99_999),
      pending(1234.6),
      pending("soon"),
      pending(undefined),
      () => jsonResponse(202, null),
      () => jsonResponse(200, { ok: true }),
    ]);
    const clock = fakeClock();

    await request("/api/v1/cases", {}, { fetch: stub.fetch, ...clock.options });

    expect(clock.waits).toEqual([500, 5000, 1235, 1000, 1000, 1000]);
  });

  it("60초 안에 끝나지 않으면 504와 안내 문장으로 실패한다", async () => {
    const stub = fakeFetch([pending(5000)]);
    const clock = fakeClock();

    const failure = await failureOf(request("/api/v1/cases", {}, { fetch: stub.fetch, ...clock.options }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(504);
    expect(failure.message).toBe("분석 서버 응답이 늦어지고 있습니다. 잠시 후 다시 시도하세요.");
    expect(failure.message).toBe(DEADLINE_ERROR);
    expect(clock.waits.reduce((sum, ms) => sum + ms, 0)).toBe(60_000);
    expect(stub.calls).toHaveLength(12);
  });

  it("마지막 대기는 남은 시간만큼만 기다린다", async () => {
    const stub = fakeFetch([pending(3500)]);
    const clock = fakeClock();

    await request("/api/v1/cases", {}, { fetch: stub.fetch, ...clock.options }).catch(() => null);

    expect(clock.waits.at(-1)).toBe(60_000 - 17 * 3500);
    expect(clock.waits.reduce((sum, ms) => sum + ms, 0)).toBe(60_000);
  });

  it("대기 중 취소하면 AbortError로 끝나고 더 요청하지 않는다", async () => {
    const stub = fakeFetch([pending(800)]);
    const controller = new AbortController();
    let waiting = 0;
    const sleep: RequestOptions["sleep"] = (_ms, signal) =>
      new Promise((_resolve, reject) => {
        waiting += 1;
        signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
      });

    const outcome = request("/api/v1/cases", { signal: controller.signal }, { fetch: stub.fetch, sleep }).catch(
      (error) => error,
    );
    await expect.poll(() => waiting).toBe(1);
    controller.abort();
    const failure = await outcome;

    expect(isAbort(failure)).toBe(true);
    expect(stub.calls).toHaveLength(1);
  });

  it("다시 보낸 조회가 오류면 서버 문장으로 실패한다", async () => {
    const stub = fakeFetch([pending(800), () => jsonResponse(503, { detail: "분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요." })]);
    const clock = fakeClock();

    const failure = await failureOf(request("/api/v1/cases", {}, { fetch: stub.fetch, ...clock.options }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(503);
    expect(failure.message).toBe("분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요.");
    expect(stub.calls).toHaveLength(2);
  });
});

describe("질문의 202 응답", () => {
  const payload = { company: "신라젠", as_of: "2019-03-21", question: "질문" };

  it("결과 경로를 id로 조회해 200 본문을 받는다", async () => {
    const answer = { company: "신라젠", as_of: "2019-03-21", display: "cards", cards: [], warnings: [] };
    const stub = fakeFetch([pending(4000, TICKET), pending(700, TICKET), () => jsonResponse(200, answer)]);
    const clock = fakeClock();
    const controller = new AbortController();

    const result = await postAsk(payload, controller.signal, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(answer);
    expect(stub.calls.map((call) => call.url)).toEqual(["/api/v1/ask", "/api/v1/result", "/api/v1/result"]);
    expect(stub.calls[1].init).toEqual({
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({ id: TICKET }),
      signal: expect.any(AbortSignal),
    });
    expect(stub.calls[2].init).toEqual(stub.calls[1].init);
    expect(clock.waits).toEqual([4000, 700]);
  });

  it("300초 안에 끝나지 않으면 504로 실패하고 질문을 다시 보내지 않는다", async () => {
    const stub = fakeFetch([pending(4000, TICKET)]);
    const clock = fakeClock();

    const failure = await failureOf(postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(504);
    expect(failure.message).toBe(DEADLINE_ERROR);
    expect(clock.waits.reduce((sum, ms) => sum + ms, 0)).toBe(300_000);
    expect(stub.calls.filter((call) => call.url === "/api/v1/ask")).toHaveLength(1);
    expect(stub.calls.filter((call) => call.url === "/api/v1/result")).toHaveLength(74);
  });

  it("결과 조회의 429는 서버 문장을 유지한다", async () => {
    const text = "오늘의 분석 한도에 도달했습니다. 내일 다시 시도하세요.";
    const stub = fakeFetch([pending(4000, TICKET), () => jsonResponse(429, { detail: text })]);
    const clock = fakeClock();

    const failure = await failureOf(postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(429);
    expect(failure.message).toBe(text);
  });

  it("id가 없는 접수 응답은 연결 오류로 처리하고 조회하지 않는다", async () => {
    const stub = fakeFetch([() => jsonResponse(202, { status: "pending", retry_after_ms: 4000 })]);
    const clock = fakeClock();

    const failure = await failureOf(postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.message).toBe(CONNECTION_ERROR);
    expect(stub.calls).toHaveLength(1);
    expect(clock.waits).toEqual([]);
  });

  it("결과 대기 중 취소하면 AbortError로 끝나고 더 조회하지 않는다", async () => {
    const stub = fakeFetch([pending(4000, TICKET)]);
    const controller = new AbortController();
    let waiting = 0;
    const sleep: RequestOptions["sleep"] = (_ms, signal) =>
      new Promise((_resolve, reject) => {
        waiting += 1;
        signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
      });

    const outcome = postAsk(payload, controller.signal, { fetch: stub.fetch, sleep }).catch((error) => error);
    await expect.poll(() => waiting).toBe(1);
    controller.abort();

    expect(isAbort(await outcome)).toBe(true);
    expect(stub.calls).toHaveLength(1);
  });
});

describe("오류 응답", () => {
  it("서버의 detail 문장을 그대로 쓴다", async () => {
    const stub = fakeFetch([() => jsonResponse(503, { detail: "분석 서버가 아직 준비되지 않았습니다." })]);

    const failure = await failureOf(request("/api/v1/companies", {}, { fetch: stub.fetch }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(503);
    expect(failure.message).toBe("분석 서버가 아직 준비되지 않았습니다.");
    expect(stub.calls).toHaveLength(1);
  });

  it("429는 서버 문장을 유지한다", async () => {
    const text = "다른 분석을 접수했습니다. 20초 뒤 다시 시도하세요.";
    const stub = fakeFetch([() => jsonResponse(429, { detail: text }, { "Retry-After": "20" })]);

    const failure = await failureOf(postAsk({ company: "a", as_of: "2019-03-21", question: "q" }, undefined, {
      fetch: stub.fetch,
    }));

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure.status).toBe(429);
    expect(failure.message).toBe(text);
    expect(stub.calls).toHaveLength(1);
  });

  it("422는 문장이 있으면 그 문장을, 없으면 입력 안내를 쓴다", async () => {
    const withText = fakeFetch([() => jsonResponse(422, { detail: "지원하지 않는 공시 패턴 조건입니다." })]);
    const withList = fakeFetch([() => jsonResponse(422, { detail: [{ loc: ["query", "as_of"], msg: "bad" }] })]);

    const first = await failureOf(request("/api/v1/screener", {}, { fetch: withText.fetch }));
    const second = await failureOf(request("/api/v1/screener", {}, { fetch: withList.fetch }));

    expect(first.status).toBe(422);
    expect(first.message).toBe("지원하지 않는 공시 패턴 조건입니다.");
    expect(second.status).toBe(422);
    expect(second.message).toBe(INPUT_ERROR);
  });

  it("문장이 없는 오류와 JSON이 아닌 200은 연결 오류 문장을 쓴다", async () => {
    const noDetail = fakeFetch([() => new Response("<html>bad gateway</html>", { status: 502 })]);
    const notJson = fakeFetch([() => new Response("<html></html>", { status: 200 })]);

    const first = await failureOf(request("/api/v1/cases", {}, { fetch: noDetail.fetch }));
    const second = await failureOf(request("/api/v1/cases", {}, { fetch: notJson.fetch }));

    expect(first.status).toBe(502);
    expect(first.message).toBe(CONNECTION_ERROR);
    expect(second).toBeInstanceOf(ApiError);
    expect(second.message).toBe(CONNECTION_ERROR);
  });

  it("네트워크 실패는 연결 오류로, 취소는 AbortError로 구분한다", async () => {
    const offline = (async () => {
      throw new TypeError("fetch failed");
    }) as unknown as typeof fetch;
    const aborted = (async () => {
      throw new DOMException("aborted", "AbortError");
    }) as unknown as typeof fetch;

    const first = await failureOf(request("/api/v1/cases", {}, { fetch: offline }));
    const second = await failureOf(request("/api/v1/cases", {}, { fetch: aborted }));

    expect(first).toBeInstanceOf(ApiError);
    expect(first.status).toBe(0);
    expect(first.message).toBe(CONNECTION_ERROR);
    expect(isAbort(second)).toBe(true);
  });
});

describe("대기 중 네트워크 실패", () => {
  const offline = () => {
    throw new TypeError("fetch failed");
  };
  const url = "/api/v1/screener?as_of=2023-08-25&scope=market";
  const payload = { company: "신라젠", as_of: "2019-03-18", question: "질문" };

  it("조회 재요청이 한 번 끊겨도 평소 간격으로 다시 보내 200 본문을 받는다", async () => {
    const body = { rows: [] };
    const stub = fakeFetch([pending(800), offline, () => jsonResponse(200, body)]);
    const clock = fakeClock();

    const result = await request(url, {}, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(body);
    expect(stub.calls.map((call) => call.url)).toEqual([url, url, url]);
    expect(clock.waits).toEqual([800, 800]);
  });

  it("조회 재요청이 세 번 연속 끊기면 연결 오류로 끝난다", async () => {
    const stub = fakeFetch([pending(800), offline]);
    const clock = fakeClock();

    const error = await failureOf(request(url, {}, { fetch: stub.fetch, ...clock.options }));

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.message).toBe(CONNECTION_ERROR);
    expect(stub.calls).toHaveLength(4);
    expect(clock.waits).toEqual([800, 800, 800]);
  });

  it("응답을 한 번이라도 받으면 연속 실패 횟수를 다시 센다", async () => {
    const body = { rows: [] };
    const stub = fakeFetch([
      pending(800),
      offline,
      offline,
      pending(600),
      offline,
      offline,
      () => jsonResponse(200, body),
    ]);
    const clock = fakeClock();

    const result = await request(url, {}, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(body);
    expect(stub.calls).toHaveLength(7);
    expect(clock.waits).toEqual([800, 800, 800, 600, 600, 600]);
  });

  it("질문 결과 조회가 한 번 끊겨도 질문을 다시 보내지 않고 결과를 받는다", async () => {
    const answer = { company: "신라젠", as_of: "2019-03-18", display: "cards", cards: [], warnings: ["유보"] };
    const stub = fakeFetch([pending(4000, TICKET), offline, pending(4000, TICKET), offline, () => jsonResponse(200, answer)]);
    const clock = fakeClock();

    const result = await postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options });

    expect(result).toEqual(answer);
    expect(stub.calls.map((call) => call.url)).toEqual([
      "/api/v1/ask",
      "/api/v1/result",
      "/api/v1/result",
      "/api/v1/result",
      "/api/v1/result",
    ]);
    expect(clock.waits).toEqual([4000, 4000, 4000, 4000]);
  });

  it("질문 결과 조회가 세 번 연속 끊기면 연결 오류로 끝나고 질문은 한 번만 보낸다", async () => {
    const stub = fakeFetch([pending(4000, TICKET), offline]);
    const clock = fakeClock();

    const error = await failureOf(postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options }));

    expect(error.status).toBe(0);
    expect(error.message).toBe(CONNECTION_ERROR);
    expect(stub.calls.map((call) => call.url)).toEqual(["/api/v1/ask", "/api/v1/result", "/api/v1/result", "/api/v1/result"]);
  });

  it("첫 요청의 네트워크 실패는 다시 보내지 않고 바로 실패한다", async () => {
    const stub = fakeFetch([offline]);
    const clock = fakeClock();

    const read = await failureOf(request(url, {}, { fetch: stub.fetch, ...clock.options }));
    const ask = await failureOf(postAsk(payload, undefined, { fetch: stub.fetch, ...clock.options }));

    expect(read.status).toBe(0);
    expect(ask.status).toBe(0);
    expect(stub.calls).toHaveLength(2);
    expect(clock.waits).toEqual([]);
  });

  it("재요청이 받은 서버 오류 응답은 다시 보내지 않고 그 문장으로 실패한다", async () => {
    const stub = fakeFetch([pending(800), offline, () => jsonResponse(503, { detail: "분석 서버가 응답하지 않습니다." })]);
    const clock = fakeClock();

    const error = await failureOf(request(url, {}, { fetch: stub.fetch, ...clock.options }));

    expect(error.status).toBe(503);
    expect(error.message).toBe("분석 서버가 응답하지 않습니다.");
    expect(stub.calls).toHaveLength(3);
  });

  it("끊긴 뒤 기다리는 동안 취소하면 AbortError로 끝나고 더 요청하지 않는다", async () => {
    const controller = new AbortController();
    const stub = fakeFetch([
      pending(800),
      () => {
        controller.abort();
        throw new TypeError("fetch failed");
      },
    ]);
    const clock = fakeClock();

    const error = await failureOf(request(url, { signal: controller.signal }, { fetch: stub.fetch, ...clock.options }));

    expect(isAbort(error)).toBe(true);
    expect(stub.calls).toHaveLength(2);
  });

  it("끊김이 이어져도 전체 제한 시간을 넘기면 504로 끝난다", async () => {
    const stub = fakeFetch([pending(5000), offline, pending(5000)]);
    let current = 0;
    const options: RequestOptions = {
      fetch: stub.fetch,
      now: () => current,
      sleep: async (ms) => {
        current += Math.max(ms, 29_000);
      },
    };

    const error = await failureOf(request(url, {}, options));

    expect(error.status).toBe(504);
    expect(error.message).toBe(DEADLINE_ERROR);
  });
});

describe("기본 대기 함수", () => {
  it("지정한 시간이 지나면 끝난다", async () => {
    await expect(abortableSleep(5)).resolves.toBeUndefined();
  });

  it("취소 신호를 받으면 바로 AbortError로 끝난다", async () => {
    const controller = new AbortController();
    const waiting = abortableSleep(60_000, controller.signal).catch((error) => error);
    controller.abort();

    expect(isAbort(await waiting)).toBe(true);
  });

  it("이미 취소된 신호면 기다리지 않는다", async () => {
    const controller = new AbortController();
    controller.abort();

    expect(isAbort(await abortableSleep(60_000, controller.signal).catch((error) => error))).toBe(true);
  });
});
