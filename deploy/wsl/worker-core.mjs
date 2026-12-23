// Worker logic without Blob, network, Python or timers: everything it touches is passed in, so it runs in tests.
//   mailbox   read(path), write(path, object, replace, ttlDays), list({prefix, limit}), del(path)
//   loopback  async path => fetch-like response ({status, json()}) of the private workspace API
//   runAsk    async {company, cutoff, question} => public ask body     (deploy/wsl/public_ask.py)
//   runLegacy async {company, cutoff, question} => legacy result object (deploy/wsl/public_result.py)
//   ledger    createLedger(database) below
import {
  ALLOWED_FIELDS, SIGNAL_PATH, STATE_PATH, VERSION, bucket, bucketDay, cachePath, canonicalParams, parseAsk, project,
  requestKey, revision, validDay, validState,
} from '../vercel/lib/v1.mjs';
import {parseAnalysis} from '../vercel/lib/request.mjs';

export const ASK_DAILY_LIMIT = 80;
export const READ_DAILY_LIMIT = 3000;
export const IDLE_MS = 30000;
export const HOT_MS = 1800;
export const WARM_MS = 50;
const HOT_WINDOW_MS = 120000;
const REFRESH_MS = 3600000;
const HEARTBEAT_MS = 300000;
const SWEEP_MS = 3600000;
const RETRY_MS = 30000;
const ASK_EXPIRY_MS = 180000;
const WARM_AGAIN_MS = 24 * 3600000;
const WARM_BATCH = 8;
const LIST_LIMIT = 100;
const STATE_TTL_DAYS = 2;
const CACHE_TTL_DAYS = 2;
const MAX_ENVELOPE_BYTES = 3 * 1024 * 1024;
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const DATED_FIELD = /(^|_)published_at$|^latest_matched_at$/;
const SOURCE_LISTS = new Set(['citations', 'mitigations', 'retrieved_sources', 'verified_evidence']);

const READ_FAILED = '요청한 데이터를 지금 준비할 수 없습니다. 잠시 후 다시 시도하세요.';
const READ_LIMIT = '오늘의 공개 조회 한도에 도달했습니다. UTC 자정 이후 다시 이용하세요.';
const ASK_EXPIRED = '분석 서버 대기 시간이 지났습니다. 다시 요청하세요.';
const ASK_LIMIT = '오늘의 공개 분석 한도에 도달했습니다. UTC 자정 이후 다시 이용하세요.';
const ASK_INTERRUPTED = '이전 실행이 중단되었습니다. 새 질문으로 다시 시도하세요.';
const ASK_UNAVAILABLE = '현재 원문 분석에 연결하지 못했습니다. 잠시 후 다시 시도하세요.';

function isRecord(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function sameSnapshot(snapshot, state) {
  return isRecord(snapshot) && isRecord(state) && ['namespace', 'run_id'].every(key =>
    typeof snapshot[key] === 'string' && snapshot[key].trim() && snapshot[key] === state[key]);
}

function utcDay(epochMs) {
  return new Date(epochMs).toISOString().slice(0, 10);
}

/** Usage ledger on a node:sqlite database: ask ids per UTC day (idempotency and limit) and a read counter. */
export function createLedger(database) {
  database.exec('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, day TEXT NOT NULL)');
  database.exec('CREATE TABLE IF NOT EXISTS reads(day TEXT PRIMARY KEY, n INTEGER NOT NULL)');
  return {
    asksOn: day => Number(database.prepare('SELECT COUNT(*) AS n FROM runs WHERE day=?').get(day).n),
    claim: (id, day) => Number(database.prepare('INSERT OR IGNORE INTO runs VALUES(?,?)').run(id, day).changes) > 0,
    release: id => { database.prepare('DELETE FROM runs WHERE id=?').run(id); },
    readsOn: day => Number(database.prepare('SELECT n FROM reads WHERE day=?').get(day)?.n ?? 0),
    countRead: day => { database.prepare('INSERT INTO reads VALUES(?,1) ON CONFLICT(day) DO UPDATE SET n=n+1').run(day); },
    prune: day => {
      database.prepare('DELETE FROM runs WHERE day < ?').run(day);
      database.prepare('DELETE FROM reads WHERE day < ?').run(day);
    },
  };
}

/** True when any publication or match date in the body is missing its day format or lies after `day`. */
export function laterPublication(value, day) {
  if (Array.isArray(value)) return value.some(item => laterPublication(item, day));
  if (!isRecord(value)) return false;
  return Object.entries(value).some(([field, item]) => {
    if (DATED_FIELD.test(field)) return item !== null && !(validDay(item) && item <= day);
    if (SOURCE_LISTS.has(field) && (!Array.isArray(item) || item.some(row => !validDay(row?.published_at)))) return true;
    return laterPublication(item, day);
  });
}

/** The read models computed ahead of any request, in the order of the contract. */
export function prewarmJobs(state, casesBody) {
  const {verified, market} = state.boundaries;
  const all = [...state.codes];
  const jobs = [{route: 'companies', params: {}}, {route: 'cases', params: {}}];
  for (const company of state.companies) {
    for (const name of ['none', ...verified]) jobs.push({route: 'workspace', params: {company, bucket: name}});
  }
  jobs.push({route: 'screener', params: {scope: 'verified', bucket: verified.at(-1) ?? 'none', conditions: all, min_matches: 1}});
  for (const name of ['none', ...market]) {
    jobs.push({route: 'screener', params: {scope: 'market', bucket: name, conditions: all, min_matches: 1}});
  }
  for (const item of Array.isArray(casesBody?.cases) ? casesBody.cases : []) {
    if (!isRecord(item) || !validDay(item.benchmark_as_of)) continue;
    const wanted = new Set((Array.isArray(item.patterns) ? item.patterns : []).map(pattern => pattern?.code));
    const codes = state.codes.filter(code => wanted.has(code));
    jobs.push({route: 'screener', params: {
      scope: 'verified', bucket: bucket(item.benchmark_as_of, verified), conditions: codes.length ? codes : all, min_matches: 1,
    }});
  }
  const seen = new Set();
  return jobs.filter(job => {
    const key = requestKey(job.route, job.params);
    if (seen.has(key) || !canonicalParams(job.route, job.params, state)) return false;
    seen.add(key);
    return true;
  });
}

function loopbackPath(route, params, day) {
  if (route === 'companies' || route === 'cases') return '/api/v1/' + route;
  const query = new URLSearchParams();
  if (route === 'workspace') {
    query.set('company', params.company);
    query.set('as_of', day);
  } else {
    query.set('as_of', day);
    query.set('conditions', params.conditions.join(','));
    query.set('min_matches', String(params.min_matches));
    query.set('scope', params.scope);
  }
  return `/api/v1/${route}?${query}`;
}

function noModelCall(body) {
  // A worker timeout can lose the receipt after the provider received the request.
  const {openai, qwen} = body.receipt?.coverage ?? {};
  return openai?.call === null && qwen?.call === null &&
    ['not_run', 'no_eligible_excerpts', 'unverified_missing_key', 'unverified_configuration'].includes(openai.status) &&
    ['not_run', 'not_run_no_verified_selection'].includes(qwen.status);
}

export function createWorker({mailbox, loopback, runAsk, runLegacy, ledger, now = Date.now, log = () => {}}) {
  let state = null;
  let warmed = new Map();
  let warmQueue = [];
  let lane = null;
  let signal;
  let rescanAt = Infinity;
  let hotUntil = 0;
  let lastRefresh = -Infinity;
  let lastBeat = -Infinity;
  let lastSweep = -Infinity;
  let retryAt = -Infinity;

  async function getJson(path) {
    const response = await loopback(path);
    if (response.status !== 200) throw new Error('loopback status');
    return response.json();
  }

  function boundaryDays(value) {
    if (!Array.isArray(value) || !value.every(validDay)) throw new Error('boundaries');
    return [...new Set(value)].sort();
  }

  /** Read the loopback API and publish the state; false (and no write) when anything is missing or inconsistent. */
  async function refresh() {
    let next, cases;
    try {
      const ready = await getJson('/ready');
      const listing = await getJson('/api/v1/companies');
      const published = await getJson('/api/v1/boundaries');
      const snapshot = listing.snapshot;
      if (!sameSnapshot(snapshot, ready)) throw new Error('snapshot');
      const boundaries = {verified: boundaryDays(published.verified), market: boundaryDays(published.market)};
      // The pattern catalogue and the filing index identity come with the screener read model.
      const scope = boundaries.market.length ? 'market' : 'verified';
      const probeDay = boundaries[scope].at(-1) ?? '1900-01-01';
      const screen = await getJson(`/api/v1/screener?as_of=${probeDay}&scope=${scope}`);
      if (!sameSnapshot(screen.snapshot, snapshot)) throw new Error('snapshot');
      const index = isRecord(screen.universe?.index) ? screen.universe.index : null;
      if (scope === 'market' && !index) throw new Error('index');
      cases = await getJson('/api/v1/cases');
      next = {
        v: VERSION,
        rev: revision({namespace: snapshot.namespace, run_id: snapshot.run_id,
          index_fetched_at: index?.fetched_at ?? '', index_row_count: index?.row_count ?? 0}),
        namespace: snapshot.namespace, run_id: snapshot.run_id,
        document_count: snapshot.document_count ?? null, capture_count: snapshot.capture_count ?? null,
        companies: listing.companies.map(company => company.name),
        codes: screen.patterns.map(pattern => pattern.code),
        boundaries, seen_at: now(),
      };
      if (!validState(next)) throw new Error('state');
    } catch (error) {
      log('state', 'unavailable', error?.message ?? '');
      return false;
    }
    await mailbox.write(STATE_PATH, next, true, STATE_TTL_DAYS);
    if (!state || state.rev !== next.rev) warmed = new Map();
    state = next;
    lastRefresh = lastBeat = now();
    warmQueue = prewarmJobs(state, cases).filter(job => {
      const at = warmed.get(requestKey(job.route, job.params));
      return at === undefined || now() - at >= WARM_AGAIN_MS;
    });
    log('state', state.rev, 'prewarm', warmQueue.length);
    return true;
  }

  /** Prove the loopback API is alive, then renew seen_at; a different run republishes everything. */
  async function heartbeat() {
    let ready;
    try {
      ready = await getJson('/ready');
    } catch {
      log('heartbeat', 'unavailable');
      return false;
    }
    if (!state || !sameSnapshot(ready, state)) return refresh();
    state = {...state, seen_at: now()};
    await mailbox.write(STATE_PATH, state, true, STATE_TTL_DAYS);
    lastBeat = now();
    return true;
  }

  /** Compute one read model for the current state and return its cache envelope. Throws on any doubt. */
  async function compute(route, params) {
    const days = route === 'workspace' ? state.boundaries.verified : route === 'screener' ? state.boundaries[params.scope] : null;
    const day = days ? bucketDay(params.bucket, days) : null;
    if (days && !day) throw new Error('bucket');
    const body = await getJson(loopbackPath(route, params, day));
    if (!isRecord(body)) throw new Error('body');
    if (route !== 'cases' && !sameSnapshot(body.snapshot, state)) throw new Error('run');
    if (day && (body.as_of !== day || laterPublication(body, day))) throw new Error('as_of');
    if (route === 'workspace' && body.company !== params.company) throw new Error('company');
    if (route === 'screener' && (body.scope !== params.scope || body.min_matches !== params.min_matches ||
        JSON.stringify(body.selected) !== JSON.stringify(params.conditions))) throw new Error('screen');
    const key = requestKey(route, params);
    const envelope = {v: VERSION, key, rev: state.rev, route, params, status: 200, body: project(route, body)};
    if (Buffer.byteLength(JSON.stringify(envelope)) > MAX_ENVELOPE_BYTES) throw new Error('size');
    return envelope;
  }

  function failure(route, params, detail) {
    return {v: VERSION, key: requestKey(route, params), rev: state.rev, route, params, status: 503, detail, at: now()};
  }

  async function store(envelope) {
    await mailbox.write(cachePath(envelope.rev, envelope.key), envelope, true, CACHE_TTL_DAYS);
    if (envelope.status === 200) warmed.set(envelope.key, now());
  }

  /** A queued object that is not JSON can never be served; null lets the caller delete it instead of stalling. */
  async function readQueued(path) {
    try {
      return await mailbox.read(path);
    } catch (error) {
      if (error instanceof SyntaxError) return null;
      throw error;
    }
  }

  async function processRead(path) {
    const job = await readQueued(path);
    const params = isRecord(job) && job.v === VERSION && job.rev === state.rev ? canonicalParams(job.route, job.params, state) : null;
    const key = params ? requestKey(job.route, params) : null;
    if (!params || job.key !== key || path !== `rq/${state.rev}/${key}.json`) {
      await mailbox.del(path);
      log('read', 'dropped');
      return;
    }
    const day = utcDay(now());
    let envelope;
    if (ledger.readsOn(day) >= READ_DAILY_LIMIT) {
      envelope = failure(job.route, params, READ_LIMIT);
    } else {
      ledger.countRead(day);
      try {
        envelope = await compute(job.route, params);
      } catch (error) {
        log('read', job.route, 'refused', error?.message ?? '');
        envelope = failure(job.route, params, READ_FAILED);
      }
    }
    await store(envelope);
    await mailbox.del(path);
    log('read', job.route, envelope.status);
  }

  /** Compute up to `max` queued prewarm jobs. Failures are left for the next publication. */
  async function warm(max = Infinity) {
    let done = 0;
    while (warmQueue.length && done < max) {
      const job = warmQueue.shift();
      try {
        await store(await compute(job.route, job.params));
      } catch (error) {
        log('prewarm', job.route, 'skipped', error?.message ?? '');
      }
      done += 1;
    }
    return done;
  }

  async function ask(input) {
    if (!state || !isRecord(input) || Object.keys(input).sort().join() !== 'company,cutoff,question') throw new Error('input');
    const wanted = parseAsk({company: input.company, as_of: input.cutoff, question: input.question}, state);
    const body = project('ask', await runAsk({company: wanted.company, cutoff: wanted.as_of, question: wanted.question}));
    if (ALLOWED_FIELDS.ask.some(field => !Object.hasOwn(body, field))) throw new Error('fields');
    if (body.company !== wanted.company || body.as_of !== wanted.as_of) throw new Error('echo');
    if (!sameSnapshot(body.receipt?.coverage?.etl, state)) throw new Error('run');
    if (!['cards', 'withheld'].includes(body.display) || !Array.isArray(body.cards)) throw new Error('display');
    if (body.display === 'withheld' && body.cards.length) throw new Error('withheld');
    if (laterPublication(body, wanted.as_of)) throw new Error('as_of');
    return body;
  }

  async function processPending(path) {
    const job = await readQueued(path);
    if (!isRecord(job) || typeof job.id !== 'string' || !UUID.test(job.id)) {
      await mailbox.del(path);
      log('job', 'dropped');
      return;
    }
    const legacy = !Object.hasOwn(job, 'kind');
    const resultPath = `results/${job.id}.json`;
    if (await mailbox.read(resultPath)) {
      await mailbox.del(path);
      return;
    }
    const failed = (code, error) => legacy ? {status: 'error', error} : {status: 'error', code, error};
    const day = utcDay(now());
    let result;
    if (now() - job.created > ASK_EXPIRY_MS) {
      result = failed('expired', ASK_EXPIRED);
    } else if (ledger.asksOn(day) >= ASK_DAILY_LIMIT) {
      result = failed('limit', ASK_LIMIT);
    } else if (!ledger.claim(job.id, day)) {
      result = failed('interrupted', ASK_INTERRUPTED);
    } else {
      try {
        if (legacy) {
          result = await runLegacy(parseAnalysis(job.input));
        } else {
          if (job.kind !== 'ask') throw new Error('kind');
          const body = await ask(job.input);
          result = {status: 'complete', v: VERSION, body};
          // A withheld answer that reached no model costs nothing, so it does not use the daily allowance.
          if (noModelCall(body)) ledger.release(job.id);
        }
      } catch {
        result = failed('unavailable', ASK_UNAVAILABLE);
      }
    }
    await mailbox.write(resultPath, result);
    await mailbox.del(path);
    // A job started just before UTC midnight can still be retried after the day rolls over.
    ledger.prune(utcDay(now() - ASK_EXPIRY_MS));
    log('job', result.status, legacy ? 'legacy' : result.code ?? 'ask');
  }

  /** Start the single ask lane on the listed jobs. The caller does not wait for it. */
  function startLane(paths) {
    let failed = false;
    lane = (async () => {
      for (const path of paths) {
        try {
          await processPending(path);
        } catch (error) {
          failed = true;
          log('job', 'failed', error?.name ?? '');
        }
      }
    })().finally(() => {
      lane = null;
      // Jobs that arrived meanwhile are picked up at once; after a failure the retry waits, so it cannot spin.
      rescanAt = failed ? now() + RETRY_MS : now();
      hotUntil = now() + HOT_WINDOW_MS;
    });
  }

  /** List and serve queued reads, then hand pending asks to the lane. */
  async function sweep() {
    let jobs = 0;
    let complete = true;
    if (state) {
      const reads = await mailbox.list({prefix: `rq/${state.rev}/`, limit: LIST_LIMIT});
      for (const item of reads.blobs) {
        await processRead(item.pathname);
        jobs += 1;
      }
      complete = !reads.hasMore;
    }
    const pending = await mailbox.list({prefix: 'pending/', limit: LIST_LIMIT});
    if (pending.blobs.length && !lane) {
      startLane(pending.blobs.map(item => item.pathname));
      jobs += pending.blobs.length;
    }
    return {jobs, complete: complete && !pending.hasMore};
  }

  /** One turn of the loop; returns how long to sleep before the next one. */
  async function tick() {
    const started = now();
    if (started >= retryAt) {
      let alive = true;
      if (!state || started - lastRefresh >= REFRESH_MS) alive = await refresh();
      else if (started - lastBeat >= HEARTBEAT_MS) alive = await heartbeat();
      if (!alive) retryAt = started + RETRY_MS;
    }
    const latest = JSON.stringify(await mailbox.read(SIGNAL_PATH)) ?? 'null';
    if (latest !== signal || now() - lastSweep >= SWEEP_MS || now() >= rescanAt) {
      rescanAt = Infinity;
      const swept = await sweep();
      if (swept.complete) {
        signal = latest;
        lastSweep = now();
      } else {
        rescanAt = now();
      }
      if (swept.jobs) hotUntil = now() + HOT_WINDOW_MS;
    }
    if (state) await warm(WARM_BATCH);
    if (warmQueue.length) return WARM_MS;
    return lane || now() < hotUntil ? HOT_MS : IDLE_MS;
  }

  return {
    refresh, heartbeat, warm, sweep, tick,
    settled: () => lane ?? Promise.resolve(),
    state: () => state,
    warmQueue: () => [...warmQueue],
  };
}
