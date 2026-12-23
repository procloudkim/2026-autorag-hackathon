// Shared rules of the public /api/v1 transport: canonical parameters, buckets, keys, validation and the
// function handlers. Imported by the Vercel functions and by the WSL worker. This module knows nothing about
// where the analysis server runs: it only talks to the mailbox it is given.
import {createHash} from 'node:crypto';

export const VERSION = 2;
// Bump when a response shape changes so that every cached body is recomputed under a new revision.
export const SCHEMA = 'riskgraph-public-2026-12-10a';
export const READ_ROUTES = ['companies', 'workspace', 'screener', 'cases'];
export const SCOPES = ['verified', 'market'];
export const CONFLICT = /already exists|overwrite|precondition|conflict/i;
export const STATE_PATH = 'state/snapshot.json';
export const SIGNAL_PATH = 'signal.json';
export const ALLOWED_FIELDS = Object.freeze({
  companies: ['snapshot', 'companies'],
  workspace: ['company', 'as_of', 'snapshot', 'coverage', 'documents', 'relations', 'evidence', 'notices'],
  screener: ['as_of', 'scope', 'snapshot', 'universe', 'patterns', 'selected', 'min_matches', 'rows', 'total_rows',
    'row_limit', 'insufficient', 'disclaimer', 'notices'],
  cases: ['cases', 'notice'],
  ask: ['company', 'as_of', 'display', 'withheld_reason', 'cards', 'warnings', 'summary', 'receipt'],
});

const STATE_MEMO_MS = 15000;
const STATE_STALE_MS = 15 * 60000;
const ERROR_FRESH_MS = 30000;
const REQUEUE_QUIET_MS = 5000;
const READ_RETRY_MS = 800;
const ASK_RETRY_MS = 4000;
const SLOT_MS = 20000;
const DAY_MS = 86400000;
const MAX_QUEUE_MEMO = 500;
const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const REV = /^[0-9a-f]{16}$/;
const CODE = /^[A-Za-z0-9_]{1,64}$/;

const NOT_READY = '분석 서버가 아직 준비되지 않았습니다.';
const NOT_RESPONDING = '분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요.';
const STORAGE_DOWN = '요청 보관소에 연결할 수 없습니다. 잠시 후 다시 시도하세요.';
const READ_FAILED = '요청한 데이터를 지금 준비할 수 없습니다. 잠시 후 다시 시도하세요.';
const ASK_REFUSED = '분석을 접수할 수 없습니다. 잠시 후 다시 시도하세요.';
const ASK_FAILED = '분석 결과를 불러올 수 없습니다. 새 질문으로 다시 시도하세요.';
const SLOT_TAKEN = '다른 분석을 접수했습니다. 20초 뒤 다시 시도하세요.';
const UNEXPECTED = '요청을 처리할 수 없습니다. 잠시 후 다시 시도하세요.';
const BAD_METHOD = '허용하지 않는 요청 방식입니다.';
const BAD_TYPE = '요청 본문은 JSON 형식이어야 합니다.';
const BAD_ID = '결과 식별자가 올바르지 않습니다.';
const BAD_FIELDS = '입력 항목을 확인하세요.';
const BAD_COMPANY = '목록에 있는 기업을 선택하세요.';
const BAD_DAY = '기준일은 1900년부터 2100년 사이의 실제 날짜여야 합니다.';
const BAD_SCOPE = '지원하지 않는 조회 범위입니다.';
const BAD_CONDITIONS = '지원하지 않는 공시 패턴 조건입니다.';
const BAD_MIN_MATCHES = '최소 일치 수는 0 이상 20 이하의 정수여야 합니다.';
const BAD_QUESTION = '질문은 1자 이상 2,000자 이하로 입력하세요.';

export class ValidationError extends Error {
  constructor(detail) {
    super(detail);
    this.name = 'ValidationError';
    this.detail = detail;
  }
}

function isRecord(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function sha256Hex(text) {
  return createHash('sha256').update(text, 'utf8').digest('hex');
}

export function revision({namespace, run_id, index_fetched_at, index_row_count}) {
  return sha256Hex([namespace, run_id, index_fetched_at, index_row_count, SCHEMA].join('|')).slice(0, 16);
}

export function validDay(value) {
  const match = typeof value === 'string' ? DAY.exec(value) : null;
  if (!match) return false;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  if (year < 1900 || year > 2100) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

/** Greatest boundary day on or before `asOf`; "none" when the day precedes every boundary. `days` is sorted. */
export function bucket(asOf, days) {
  let found = 'none';
  for (const day of days) {
    if (day > asOf) break;
    found = day;
  }
  return found;
}

/** The day the worker computes a bucket with, or null when the bucket is not one of the boundaries. */
export function bucketDay(name, days) {
  if (name !== 'none') return days.includes(name) ? name : null;
  if (!days.length) return '1900-01-01';
  const [year, month, day] = days[0].split('-').map(Number);
  return new Date(Date.UTC(year, month - 1, day) - DAY_MS).toISOString().slice(0, 10);
}

export function requestKey(route, params) {
  return sha256Hex(JSON.stringify({v: VERSION, route, params})).slice(0, 32);
}

export function ticket(rev, key) {
  return `r.${rev}.${key}`;
}

export function cachePath(rev, key) {
  return `cache/${rev}/${key}.json`;
}

export function queuePath(rev, key) {
  return `rq/${rev}/${key}.json`;
}

function sortedDays(days) {
  return Array.isArray(days) && days.every(validDay) && days.every((day, index) => index === 0 || days[index - 1] < day);
}

export function validState(state) {
  return isRecord(state) && state.v === VERSION && typeof state.rev === 'string' && REV.test(state.rev) &&
    Array.isArray(state.companies) && state.companies.every(name => typeof name === 'string' && name.length > 0) &&
    Array.isArray(state.codes) && state.codes.every(code => typeof code === 'string' && CODE.test(code)) &&
    new Set(state.codes).size === state.codes.length &&
    isRecord(state.boundaries) && sortedDays(state.boundaries.verified) && sortedDays(state.boundaries.market) &&
    Number.isFinite(state.seen_at);
}

function onlyKeys(source, allowed) {
  if (!isRecord(source)) throw new ValidationError(BAD_FIELDS);
  for (const key of Object.keys(source)) {
    if (!allowed.includes(key)) throw new ValidationError(BAD_FIELDS);
  }
}

function canonicalCompany(value, state) {
  if (typeof value !== 'string' || value.length > 400) throw new ValidationError(BAD_COMPANY);
  const wanted = value.normalize('NFC').trim();
  const name = state.companies.find(candidate => candidate.normalize('NFC') === wanted);
  if (name === undefined) throw new ValidationError(BAD_COMPANY);
  return name;
}

function requestedDay(value) {
  if (!validDay(value)) throw new ValidationError(BAD_DAY);
  return value;
}

function canonicalConditions(value, state) {
  if (value === undefined) return [...state.codes];
  if (typeof value !== 'string' || value.length > 400) throw new ValidationError(BAD_CONDITIONS);
  const wanted = new Set(value.split(',').map(code => code.trim()).filter(Boolean));
  for (const code of wanted) {
    if (!state.codes.includes(code)) throw new ValidationError(BAD_CONDITIONS);
  }
  return wanted.size ? state.codes.filter(code => wanted.has(code)) : [...state.codes];
}

function minimumMatches(value) {
  if (value === undefined) return 1;
  if (typeof value !== 'string' || !/^\d{1,2}$/.test(value) || Number(value) > 20) throw new ValidationError(BAD_MIN_MATCHES);
  return Number(value);
}

/** Validate a public GET query and return the canonical parameters plus the requested day. */
export function parseRead(route, query, state) {
  const given = query ?? {};
  if (route === 'companies' || route === 'cases') {
    onlyKeys(given, []);
    return {params: {}, as_of: null};
  }
  if (route === 'workspace') {
    onlyKeys(given, ['company', 'as_of']);
    const company = canonicalCompany(given.company, state);
    const asOf = requestedDay(given.as_of);
    return {params: {company, bucket: bucket(asOf, state.boundaries.verified)}, as_of: asOf};
  }
  if (route === 'screener') {
    onlyKeys(given, ['as_of', 'conditions', 'min_matches', 'scope']);
    const asOf = requestedDay(given.as_of);
    const scope = given.scope === undefined ? 'verified' : given.scope;
    if (!SCOPES.includes(scope)) throw new ValidationError(BAD_SCOPE);
    const conditions = canonicalConditions(given.conditions, state);
    const minMatches = minimumMatches(given.min_matches);
    return {params: {scope, bucket: bucket(asOf, state.boundaries[scope]), conditions, min_matches: minMatches}, as_of: asOf};
  }
  throw new ValidationError(BAD_FIELDS);
}

function exactKeys(value, keys) {
  return isRecord(value) && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

/** Re-validate parameters that were stored in a job; null unless they are already canonical for this state. */
export function canonicalParams(route, params, state) {
  if (route === 'companies' || route === 'cases') return exactKeys(params, []) ? {} : null;
  if (route === 'workspace') {
    if (!exactKeys(params, ['company', 'bucket']) || !state.companies.includes(params.company)) return null;
    if (typeof params.bucket !== 'string' || bucketDay(params.bucket, state.boundaries.verified) === null) return null;
    return {company: params.company, bucket: params.bucket};
  }
  if (route === 'screener') {
    if (!exactKeys(params, ['scope', 'bucket', 'conditions', 'min_matches']) || !SCOPES.includes(params.scope)) return null;
    if (typeof params.bucket !== 'string' || bucketDay(params.bucket, state.boundaries[params.scope]) === null) return null;
    const codes = params.conditions;
    if (!Array.isArray(codes) || !codes.length || !codes.every(code => state.codes.includes(code))) return null;
    if (JSON.stringify(state.codes.filter(code => codes.includes(code))) !== JSON.stringify(codes)) return null;
    if (!Number.isInteger(params.min_matches) || params.min_matches < 0 || params.min_matches > 20) return null;
    return {scope: params.scope, bucket: params.bucket, conditions: [...codes], min_matches: params.min_matches};
  }
  return null;
}

/** Validate a public ask body. The question is trimmed; the company is the published spelling. */
export function parseAsk(body, state) {
  onlyKeys(body, ['company', 'as_of', 'question']);
  const company = canonicalCompany(body.company, state);
  const asOf = requestedDay(body.as_of);
  const question = typeof body.question === 'string' ? body.question.trim() : '';
  if (!question || question.length > 2000) throw new ValidationError(BAD_QUESTION);
  return {company, as_of: asOf, question};
}

/** Keep only the allow-listed top-level fields of a response body. */
export function project(route, body) {
  if (!Object.hasOwn(ALLOWED_FIELDS, route) || !isRecord(body)) throw new Error('unprojectable body');
  const view = {};
  for (const field of ALLOWED_FIELDS[route]) {
    if (Object.hasOwn(body, field)) view[field] = body[field];
  }
  return view;
}

/** True when a stored cache object belongs to exactly this request. */
export function sameRequest(stored, request) {
  return isRecord(stored) && stored.v === VERSION && stored.key === request.key && stored.rev === request.rev &&
    stored.route === request.route && JSON.stringify(stored.params) === JSON.stringify(request.params);
}

function reply(res, status, body, headers = {}) {
  res.setHeader('Cache-Control', 'private, no-store');
  for (const [name, value] of Object.entries(headers)) res.setHeader(name, value);
  res.status(status).json(body);
}

function refuseMethod(req, res, method) {
  if (req.method === method) return false;
  reply(res, 405, {detail: BAD_METHOD}, {Allow: method});
  return true;
}

function sendsJson(req) {
  const type = req.headers?.['content-type'];
  return typeof type === 'string' && type.toLowerCase().startsWith('application/json');
}

/**
 * Build the six route handlers. `mailbox` offers read(path) and write(path, object, replace, ttlDays);
 * `now` returns epoch milliseconds and `uuid` a lowercase UUID.
 */
export function createHandlers({mailbox, now, uuid}) {
  let memo = null;
  const queued = new Map();
  const queueing = new Map();

  async function currentState() {
    if (!memo || now() - memo.at >= STATE_MEMO_MS || now() < memo.at) {
      const stored = await mailbox.read(STATE_PATH);
      memo = {at: now(), state: validState(stored) ? stored : null};
    }
    return memo.state;
  }

  /** Answer 503 and return null unless a fresh, well-formed state is published. */
  async function liveState(res) {
    let state;
    try {
      state = await currentState();
    } catch {
      reply(res, 503, {detail: STORAGE_DOWN});
      return null;
    }
    if (!state) {
      reply(res, 503, {detail: NOT_READY});
      return null;
    }
    // Older than the limit, or stamped further ahead than any clock difference explains: not a live worker.
    if (Math.abs(now() - state.seen_at) > STATE_STALE_MS) {
      reply(res, 503, {detail: NOT_RESPONDING});
      return null;
    }
    return state;
  }

  async function wake(id) {
    // A lost wake-up is recovered by the worker's periodic sweep.
    try { await mailbox.write(SIGNAL_PATH, {id, at: now()}, true); } catch {}
  }

  function recentlyQueued(key) {
    const at = queued.get(key);
    return at !== undefined && now() >= at && now() - at < REQUEUE_QUIET_MS;
  }

  function rememberQueued(key) {
    if (queued.size >= MAX_QUEUE_MEMO) queued.clear();
    queued.set(key, now());
  }

  async function writeJob(request, memoKey) {
    try {
      await mailbox.write(queuePath(request.rev, request.key), {v: VERSION, ...request, created: now()});
    } catch (error) {
      if (!CONFLICT.test(String(error?.message))) throw error;
    }
    rememberQueued(memoKey);
    await wake(ticket(request.rev, request.key));
  }

  /** Queue a read once: misses that arrive together share one job write and one wake-up. */
  function enqueueRead(request) {
    const memoKey = request.rev + request.key;
    if (recentlyQueued(memoKey)) return Promise.resolve();
    let writing = queueing.get(memoKey);
    if (!writing) {
      writing = writeJob(request, memoKey).finally(() => queueing.delete(memoKey));
      queueing.set(memoKey, writing);
    }
    return writing;
  }

  /** A stored object that is not JSON can never be served: treat it as absent so that it is recomputed. */
  async function readCached(path) {
    try {
      return await mailbox.read(path);
    } catch (error) {
      if (error instanceof SyntaxError) return null;
      throw error;
    }
  }

  function readHandler(route) {
    return async function handler(req, res) {
      if (refuseMethod(req, res, 'GET')) return;
      const state = await liveState(res);
      if (!state) return;
      let parsed;
      try {
        parsed = parseRead(route, req.query, state);
      } catch (error) {
        return reply(res, 422, {detail: error instanceof ValidationError ? error.detail : BAD_FIELDS});
      }
      const request = {key: requestKey(route, parsed.params), rev: state.rev, route, params: parsed.params};
      try {
        const stored = await readCached(cachePath(request.rev, request.key));
        if (sameRequest(stored, request)) {
          if (stored.status === 200 && isRecord(stored.body)) {
            const body = project(route, stored.body);
            if (parsed.as_of !== null) body.as_of = parsed.as_of;
            return reply(res, 200, body);
          }
          const age = now() - stored.at;
          if (stored.status === 503 && Number.isFinite(stored.at) && age >= 0 && age < ERROR_FRESH_MS) {
            return reply(res, 503, {detail: typeof stored.detail === 'string' ? stored.detail : READ_FAILED});
          }
        }
        await enqueueRead(request);
      } catch {
        return reply(res, 503, {detail: STORAGE_DOWN});
      }
      return reply(res, 202, {id: ticket(request.rev, request.key), status: 'pending', retry_after_ms: READ_RETRY_MS});
    };
  }

  async function ask(req, res) {
    if (refuseMethod(req, res, 'POST')) return;
    if (!sendsJson(req)) return reply(res, 415, {detail: BAD_TYPE});
    const state = await liveState(res);
    if (!state) return;
    let input;
    try {
      input = parseAsk(req.body, state);
    } catch (error) {
      return reply(res, 422, {detail: error instanceof ValidationError ? error.detail : BAD_FIELDS});
    }
    const id = uuid();
    const created = now();
    const job = {id, created, kind: 'ask', input: {company: input.company, cutoff: input.as_of, question: input.question}};
    try {
      await mailbox.write(`pending/${Math.floor(created / SLOT_MS)}.json`, job);
    } catch (error) {
      if (CONFLICT.test(String(error?.message))) return reply(res, 429, {detail: SLOT_TAKEN}, {'Retry-After': '20'});
      return reply(res, 503, {detail: ASK_REFUSED});
    }
    await wake(id);
    return reply(res, 202, {id, status: 'pending', retry_after_ms: ASK_RETRY_MS});
  }

  async function result(req, res) {
    if (refuseMethod(req, res, 'POST')) return;
    if (!sendsJson(req)) return reply(res, 415, {detail: BAD_TYPE});
    let body;
    try {
      body = req.body;
    } catch {
      return reply(res, 400, {detail: BAD_ID});
    }
    if (!isRecord(body) || typeof body.id !== 'string' || !UUID.test(body.id)) return reply(res, 400, {detail: BAD_ID});
    if (Object.keys(body).length !== 1) return reply(res, 422, {detail: BAD_FIELDS});
    let stored;
    try {
      stored = await mailbox.read(`results/${body.id}.json`);
    } catch {
      return reply(res, 503, {detail: STORAGE_DOWN});
    }
    if (!stored) return reply(res, 202, {id: body.id, status: 'pending', retry_after_ms: ASK_RETRY_MS});
    if (isRecord(stored) && stored.status === 'complete' && stored.v === VERSION && isRecord(stored.body)) {
      return reply(res, 200, project('ask', stored.body));
    }
    const detail = isRecord(stored) && stored.status === 'error' && typeof stored.error === 'string' ? stored.error : ASK_FAILED;
    if (isRecord(stored) && stored.status === 'error' && stored.code === 'limit') {
      const untilUtcMidnight = Math.max(1, Math.ceil((DAY_MS - (now() % DAY_MS)) / 1000));
      return reply(res, 429, {detail}, {'Retry-After': String(untilUtcMidnight)});
    }
    return reply(res, 503, {detail});
  }

  /** No failure may leave the function unanswered or without the cache header. */
  function guarded(handler) {
    return async function route(req, res) {
      try {
        await handler(req, res);
      } catch {
        reply(res, 503, {detail: UNEXPECTED});
      }
    };
  }

  return {
    companies: guarded(readHandler('companies')), workspace: guarded(readHandler('workspace')),
    screener: guarded(readHandler('screener')), cases: guarded(readHandler('cases')),
    ask: guarded(ask), result: guarded(result),
  };
}
