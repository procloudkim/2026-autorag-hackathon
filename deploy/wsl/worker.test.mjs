import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {requestKey, revision, sameRequest} from '../vercel/lib/v1.mjs';
import {createLedger, createWorker, laterPublication, prewarmJobs, ASK_DAILY_LIMIT, READ_DAILY_LIMIT} from './worker-core.mjs';

const T = Date.UTC(2026, 11, 10, 9, 0, 0);
const DAY = '2026-12-10';
const ETL = {namespace: 'ns', run_id: 'run-1'};
const UUID = '11111111-2222-4333-8444-555555555555';
const UUID_B = '99999999-2222-4333-8444-555555555555';
const VERIFIED = ['2019-03-21', '2019-07-10'];
const MARKET = ['2023-08-18', '2023-09-01'];
const CODES = ['cb', 'rights', 'owner'];
const INDEX = {fetched_at: '2026-12-01T00:00:00+00:00', row_count: 1972};
const REV = revision({namespace: 'ns', run_id: 'run-1', index_fetched_at: INDEX.fetched_at, index_row_count: INDEX.row_count});

function fakeMailbox(initial = {}) {
  const store = new Map(Object.entries(initial).map(([path, value]) => [path, JSON.stringify(value)]));
  const writes = [];
  const deleted = [];
  return {
    store, writes, deleted,
    object(path) { return store.has(path) ? JSON.parse(store.get(path)) : null; },
    paths(prefix) { return [...store.keys()].filter(path => path.startsWith(prefix)).sort(); },
    put(path, value) { store.set(path, JSON.stringify(value)); },
    async read(path) { return this.object(path); },
    async write(path, value, replace = false, ttlDays = 1) {
      if (!replace && store.has(path)) throw new Error('This blob already exists');
      writes.push({path, replace, ttlDays});
      store.set(path, JSON.stringify(value));
    },
    async list({prefix, limit = 1000}) {
      const found = this.paths(prefix);
      return {blobs: found.slice(0, limit).map(pathname => ({pathname})), hasMore: found.length > limit};
    },
    async del(path) { deleted.push(path); store.delete(path); },
  };
}

function fakeLoopback(overrides = {}) {
  const snapshot = {namespace: 'ns', run_id: 'run-1'};
  const routes = {
    '/ready': () => ({status: 'ready', ...snapshot, document_count: 33, capture_count: 40}),
    '/api/v1/companies': () => ({
      snapshot: {status: 'ready', ...snapshot, document_count: 33, capture_count: 40},
      companies: [{name: '신라젠', default_as_of: '2019-07-10'}, {name: '태영건설', default_as_of: '2023-10-18'}], internal: 'drop',
    }),
    '/api/v1/boundaries': () => ({verified: VERIFIED, market: MARKET}),
    '/api/v1/workspace': query => ({
      company: query.company, as_of: query.as_of, snapshot, coverage: {status: 'ok'},
      documents: [{document_id: 'd1', published_at: query.as_of}], relations: [], evidence: {}, notices: [], internal: 'drop',
    }),
    '/api/v1/screener': query => ({
      as_of: query.as_of, scope: query.scope ?? 'verified', snapshot,
      universe: {index: query.scope === 'market' ? INDEX : null, last_published_at: query.as_of},
      patterns: CODES.map(code => ({code, label: code})), selected: (query.conditions ?? CODES.join(',')).split(','),
      min_matches: Number(query.min_matches ?? 1), rows: [], total_rows: 0, row_limit: 100, insufficient: [],
      disclaimer: 'd', notices: [], internal: 'drop',
    }),
    '/api/v1/cases': () => ({
      cases: [
        {case_id: 'a', company: '신라젠', benchmark_as_of: '2019-07-10', patterns: [{code: 'owner'}, {code: 'cb'}]},
        {case_id: 'b', company: '태영건설', benchmark_as_of: '2019-01-01', patterns: []},
      ],
      notice: 'n',
    }),
    ...overrides,
  };
  const calls = [];
  const loopback = async path => {
    calls.push(path);
    const url = new URL(path, 'http://loopback.invalid');
    const route = routes[url.pathname];
    const body = route ? route(Object.fromEntries(url.searchParams)) : null;
    if (!body) return {status: route ? 503 : 404, ok: false, json: async () => ({detail: 'no'})};
    return {status: 200, ok: true, json: async () => JSON.parse(JSON.stringify(body))};
  };
  loopback.calls = calls;
  loopback.routes = routes;
  return loopback;
}

function setup({objects = {}, routes = {}, runAsk, runLegacy} = {}) {
  const clock = {t: T};
  const mailbox = fakeMailbox(objects);
  const loopback = fakeLoopback(routes);
  const ledger = createLedger(new DatabaseSync(':memory:'));
  const asked = [];
  const legacy = [];
  const logs = [];
  const worker = createWorker({
    mailbox, loopback, ledger, now: () => clock.t, log: (...line) => logs.push(line.join(' ')),
    runAsk: runAsk ?? (async input => { asked.push(input); return askBody(); }),
    runLegacy: runLegacy ?? (async input => { legacy.push(input); return {status: 'complete', cards: [], receipt: {}, warnings: []}; }),
  });
  return {clock, mailbox, loopback, ledger, worker, asked, legacy, logs};
}

function askBody(patch = {}) {
  return {
    company: '신라젠', as_of: '2019-07-10', question: 'drop me', display: 'cards', withheld_reason: null, cards: [{title: 't'}],
    warnings: [], summary: {eligible: 3},
    receipt: {coverage: {etl: ETL, openai: {status: 'verified', call: {http_status: 200}}, qwen: {status: 'verified', call: {http_status: 200}}}},
    ...patch,
  };
}

function readJob(route, params, patch = {}) {
  const key = requestKey(route, params);
  return [`rq/${REV}/${key}.json`, {v: 2, key, rev: REV, route, params, created: T, ...patch}];
}
const cacheOf = (route, params) => `cache/${REV}/${requestKey(route, params)}.json`;
const askJob = (id = UUID, patch = {}) => ({id, created: T, kind: 'ask', input: {company: '신라젠', cutoff: '2019-07-10', question: '조건은?'}, ...patch});

async function ready(context) {
  assert.equal(await context.worker.refresh(), true);
  await context.worker.warm();
  context.mailbox.writes.length = 0;
  context.loopback.calls.length = 0;
  return context;
}

test('refresh publishes the state from the loopback API', async () => {
  const {worker, mailbox, loopback} = setup();
  assert.equal(await worker.refresh(), true);
  const state = mailbox.object('state/snapshot.json');
  assert.deepEqual(state, {
    v: 2, rev: REV, namespace: 'ns', run_id: 'run-1', document_count: 33, capture_count: 40,
    companies: ['신라젠', '태영건설'], codes: CODES, boundaries: {verified: VERIFIED, market: MARKET}, seen_at: T,
  });
  assert.match(state.rev, /^[0-9a-f]{16}$/);
  assert.deepEqual(mailbox.writes, [{path: 'state/snapshot.json', replace: true, ttlDays: 2}]);
  assert.deepEqual(loopback.calls.slice(0, 3), ['/ready', '/api/v1/companies', '/api/v1/boundaries']);
  assert.deepEqual(worker.state(), state);
});

test('refresh refuses missing identities and a screener from another load', async () => {
  for (const namespace of [undefined, '', '  ', 1]) {
    const snapshot = {namespace, run_id: 'run-1'};
    const {worker} = setup({routes: {
      '/ready': () => ({status: 'ready', ...snapshot}),
      '/api/v1/companies': () => ({snapshot, companies: [{name: '신라젠'}]}),
      '/api/v1/screener': () => ({snapshot, patterns: [{code: 'cb'}], universe: {index: INDEX}}),
    }});
    assert.equal(await worker.refresh(), false);
  }
  const {worker, loopback, mailbox} = setup();
  switchScreenerRun(loopback, 'old');
  assert.equal(await worker.refresh(), false);
  assert.deepEqual(mailbox.writes, []);
});

function switchScreenerRun(loopback, run_id) {
  const screen = loopback.routes['/api/v1/screener'];
  loopback.routes['/api/v1/screener'] = query => ({...screen(query), snapshot: {...ETL, run_id}});
}

test('the revision changes with the run and with the filing index', async () => {
  const other = setup({routes: {'/ready': () => ({status: 'ready', namespace: 'ns', run_id: 'run-2'}),
    '/api/v1/companies': () => ({snapshot: {namespace: 'ns', run_id: 'run-2', document_count: 1, capture_count: 1}, companies: []})}});
  switchScreenerRun(other.loopback, 'run-2');
  await other.worker.refresh();
  assert.notEqual(other.worker.state().rev, REV);
  const noIndex = setup({routes: {'/api/v1/boundaries': () => ({verified: VERIFIED, market: []})}});
  await noIndex.worker.refresh();
  assert.equal(noIndex.worker.state().rev, revision({namespace: 'ns', run_id: 'run-1', index_fetched_at: '', index_row_count: 0}));
  assert.deepEqual(noIndex.worker.state().codes, CODES);
});

test('refresh publishes nothing when the loopback API is down or inconsistent', async () => {
  for (const routes of [{'/ready': () => null}, {'/api/v1/boundaries': () => null},
    {'/api/v1/boundaries': () => ({verified: ['2019-02-30'], market: []})},
    {'/ready': () => ({status: 'ready', namespace: 'ns', run_id: 'run-9'})}]) {
    const {worker, mailbox} = setup({routes});
    assert.equal(await worker.refresh(), false);
    assert.deepEqual(mailbox.writes, []);
    assert.equal(worker.state(), null);
  }
});

test('the prewarm list is exactly the contract list', async () => {
  const {worker} = setup();
  await worker.refresh();
  const all = {conditions: CODES, min_matches: 1};
  const cases = (await (await fakeLoopback()('/api/v1/cases')).json());
  assert.deepEqual(prewarmJobs(worker.state(), cases), [
    {route: 'companies', params: {}},
    {route: 'cases', params: {}},
    {route: 'workspace', params: {company: '신라젠', bucket: 'none'}},
    {route: 'workspace', params: {company: '신라젠', bucket: '2019-03-21'}},
    {route: 'workspace', params: {company: '신라젠', bucket: '2019-07-10'}},
    {route: 'workspace', params: {company: '태영건설', bucket: 'none'}},
    {route: 'workspace', params: {company: '태영건설', bucket: '2019-03-21'}},
    {route: 'workspace', params: {company: '태영건설', bucket: '2019-07-10'}},
    {route: 'screener', params: {scope: 'verified', bucket: '2019-07-10', ...all}},
    {route: 'screener', params: {scope: 'market', bucket: 'none', ...all}},
    {route: 'screener', params: {scope: 'market', bucket: '2023-08-18', ...all}},
    {route: 'screener', params: {scope: 'market', bucket: '2023-09-01', ...all}},
    {route: 'screener', params: {scope: 'verified', bucket: '2019-07-10', conditions: ['cb', 'owner'], min_matches: 1}},
    {route: 'screener', params: {scope: 'verified', bucket: 'none', ...all}},
  ]);
});

test('warming computes every prewarm job once and does not use the daily read allowance', async () => {
  const {worker, mailbox, loopback, ledger, clock} = setup();
  await worker.refresh();
  assert.equal(await worker.warm(), 14);
  assert.equal(mailbox.paths(`cache/${REV}/`).length, 14);
  for (const path of mailbox.paths(`cache/${REV}/`)) {
    const stored = mailbox.object(path);
    assert.equal(stored.status, 200);
    assert.equal(sameRequest(stored, {key: stored.key, rev: REV, route: stored.route, params: stored.params}), true);
    assert.equal(path, `cache/${REV}/${requestKey(stored.route, stored.params)}.json`);
  }
  assert.equal(mailbox.writes.filter(write => write.path.startsWith('cache/')).every(write => write.replace && write.ttlDays === 2), true);
  assert.equal(ledger.readsOn(DAY), 0);
  assert.ok(loopback.calls.includes('/api/v1/workspace?company=%EC%8B%A0%EB%9D%BC%EC%A0%A0&as_of=2019-03-20'), 'none uses the day before');
  assert.ok(loopback.calls.includes('/api/v1/screener?as_of=2023-08-17&conditions=cb%2Crights%2Cowner&min_matches=1&scope=market'));
  clock.t += 3600000;
  loopback.calls.length = 0;
  await worker.refresh();
  assert.equal(await worker.warm(), 0, 'still warm an hour later');
  clock.t += 24 * 3600000;
  await worker.refresh();
  assert.equal(await worker.warm(), 14, 'recomputed before the two day expiry');
});

test('a read job writes the cache envelope and deletes the job', async () => {
  const params = {company: '신라젠', bucket: '2019-03-21'};
  const context = await ready(setup());
  const {worker, mailbox, loopback, ledger} = context;
  const [path, job] = readJob('workspace', params);
  mailbox.put(path, job);
  mailbox.store.delete(cacheOf('workspace', params));
  const swept = await worker.sweep();
  assert.equal(swept.jobs, 1);
  assert.deepEqual(loopback.calls, ['/api/v1/workspace?company=%EC%8B%A0%EB%9D%BC%EC%A0%A0&as_of=2019-03-21']);
  assert.deepEqual(mailbox.object(cacheOf('workspace', params)), {
    v: 2, key: job.key, rev: REV, route: 'workspace', params, status: 200,
    body: {company: '신라젠', as_of: '2019-03-21', snapshot: {namespace: 'ns', run_id: 'run-1'}, coverage: {status: 'ok'},
      documents: [{document_id: 'd1', published_at: '2019-03-21'}], relations: [], evidence: {}, notices: []},
  });
  assert.deepEqual(mailbox.writes, [{path: cacheOf('workspace', params), replace: true, ttlDays: 2}]);
  assert.deepEqual(mailbox.deleted, [path]);
  assert.equal(mailbox.object(path), null);
  assert.equal(ledger.readsOn(DAY), 1);
});

test('a body with a publication later than the bucket day is refused', async () => {
  const leak = query => ({company: query.company, as_of: query.as_of, snapshot: {namespace: 'ns', run_id: 'run-1'}, coverage: {},
    documents: [{published_at: '2019-03-21'}], relations: [{published_at: '2019-03-22'}], evidence: {}, notices: []});
  const context = await ready(setup());
  const {worker, mailbox, clock} = context;
  context.loopback.routes['/api/v1/workspace'] = leak;
  const params = {company: '신라젠', bucket: '2019-03-21'};
  const [path, job] = readJob('workspace', params);
  mailbox.put(path, job);
  clock.t += 1000;
  await worker.sweep();
  const stored = mailbox.object(cacheOf('workspace', params));
  assert.deepEqual(stored, {v: 2, key: job.key, rev: REV, route: 'workspace', params, status: 503,
    detail: '요청한 데이터를 지금 준비할 수 없습니다. 잠시 후 다시 시도하세요.', at: T + 1000});
  assert.equal(mailbox.object(path), null);
  assert.equal(JSON.stringify(stored).includes('2019-03-22'), false);
});

test('laterPublication inspects every dated field at any depth', () => {
  assert.equal(laterPublication({a: [{published_at: '2019-03-21'}], b: {c: {latest_published_at: '2019-03-20'}}}, '2019-03-21'), false);
  for (const body of [{rows: [{matched: [{documents: [{published_at: '2019-03-22'}]}]}]}, {universe: {last_published_at: '2019-04-01'}},
    {rows: [{latest_matched_at: '2020-01-01'}]}, {evidence: {e1: {published_at: '2019-03-22'}}}, {published_at: 20190322},
    {documents: [{published_at: '2019-03-21T23:59:59'}]}]) {
    assert.equal(laterPublication(body, '2019-03-21'), true, JSON.stringify(body));
  }
  assert.equal(laterPublication({universe: {first_published_at: null, last_published_at: null}, rows: [{latest_matched_at: null}]}, '2019-03-21'), false);
});

test('a body from another run or for another day is refused', async () => {
  for (const patch of [{snapshot: {namespace: 'ns', run_id: 'run-2'}}, {snapshot: {namespace: 'other', run_id: 'run-1'}},
    {as_of: '2019-03-20'}, {company: '태영건설'}]) {
    const context = await ready(setup());
    const original = context.loopback.routes['/api/v1/workspace'];
    context.loopback.routes['/api/v1/workspace'] = query => ({...original(query), ...patch});
    const params = {company: '신라젠', bucket: '2019-03-21'};
    const [path, job] = readJob('workspace', params);
    context.mailbox.put(path, job);
    await context.worker.sweep();
    assert.equal(context.mailbox.object(cacheOf('workspace', params)).status, 503, JSON.stringify(patch));
  }
});

test('a failing loopback read is stored as an error envelope', async () => {
  const context = await ready(setup());
  context.loopback.routes['/api/v1/cases'] = () => null;
  const [path, job] = readJob('cases', {});
  context.mailbox.put(path, job);
  await context.worker.sweep();
  assert.equal(context.mailbox.object(cacheOf('cases', {})).status, 503);
  assert.equal(context.mailbox.object(path), null);
});

test('an oversized body is stored as an error envelope', async () => {
  const context = await ready(setup());
  context.loopback.routes['/api/v1/cases'] = () => ({cases: ['x'.repeat(3 * 1024 * 1024)], notice: 'n'});
  const [path, job] = readJob('cases', {});
  context.mailbox.put(path, job);
  await context.worker.sweep();
  assert.equal(context.mailbox.object(cacheOf('cases', {})).status, 503);
});

test('unknown routes and parameters are deleted without computing', async () => {
  const context = await ready(setup());
  const {worker, mailbox, loopback} = context;
  const good = {company: '신라젠', bucket: '2019-03-21'};
  const jobs = [
    readJob('ask', {}),
    readJob('workspace', {company: '모르는기업', bucket: 'none'}),
    readJob('workspace', {company: '신라젠', bucket: '2019-03-22'}),
    readJob('screener', {scope: 'verified', bucket: 'none', conditions: ['owner', 'cb'], min_matches: 1}),
    readJob('workspace', good, {key: 'f'.repeat(32)}),
    readJob('workspace', good, {v: 1}),
    readJob('workspace', good, {rev: 'fedcba9876543210'}),
    [`rq/${REV}/${'e'.repeat(32)}.json`, {v: 2, key: requestKey('workspace', good), rev: REV, route: 'workspace', params: good}],
    [`rq/${REV}/not-a-key.json`, 'text'],
  ];
  const before = mailbox.paths('cache/');
  for (const [path, job] of jobs) {
    mailbox.put(path, job);
    await worker.sweep();
    assert.equal(mailbox.object(path), null, path);
  }
  assert.deepEqual(loopback.calls, []);
  assert.deepEqual(mailbox.writes, []);
  assert.deepEqual(mailbox.paths('cache/'), before);
});

test('the daily read allowance stops further computations', async () => {
  const context = await ready(setup());
  const {worker, mailbox, loopback, ledger} = context;
  assert.equal(READ_DAILY_LIMIT, 3000);
  for (let n = 0; n < READ_DAILY_LIMIT; n += 1) ledger.countRead(DAY);
  const params = {company: '신라젠', bucket: 'none'};
  const [path, job] = readJob('workspace', params);
  mailbox.store.delete(cacheOf('workspace', params));
  mailbox.put(path, job);
  await worker.sweep();
  assert.deepEqual(loopback.calls, []);
  const stored = mailbox.object(cacheOf('workspace', params));
  assert.equal(stored.status, 503);
  assert.match(stored.detail, /한도/);
  assert.equal(mailbox.object(path), null);
  assert.equal(ledger.readsOn(DAY), READ_DAILY_LIMIT);
});

test('an ask job goes through runAsk and stores a v2 result', async () => {
  const context = await ready(setup({objects: {'pending/1.json': askJob()}}));
  const {worker, mailbox, asked, legacy, ledger} = context;
  await worker.sweep();
  await worker.settled();
  assert.deepEqual(asked, [{company: '신라젠', cutoff: '2019-07-10', question: '조건은?'}]);
  assert.deepEqual(legacy, []);
  const stored = mailbox.object(`results/${UUID}.json`);
  assert.equal(stored.status, 'complete');
  assert.equal(stored.v, 2);
  assert.equal('question' in stored.body, false);
  assert.deepEqual(Object.keys(stored.body), ['company', 'as_of', 'display', 'withheld_reason', 'cards', 'warnings', 'summary', 'receipt']);
  assert.equal(mailbox.object('pending/1.json'), null);
  assert.equal(ledger.asksOn(DAY), 1);
  assert.deepEqual(mailbox.writes, [{path: `results/${UUID}.json`, replace: false, ttlDays: 1}]);
});

test('an ask without any model call does not use the daily allowance', async () => {
  const free = askBody({display: 'cards', cards: [], warnings: ['근거 없음'],
    receipt: {coverage: {etl: ETL, openai: {status: 'not_run', call: null}, qwen: {status: 'not_run', call: null}}}});
  const context = await ready(setup({objects: {'pending/1.json': askJob()}, runAsk: async () => free}));
  await context.worker.sweep();
  await context.worker.settled();
  assert.equal(context.mailbox.object(`results/${UUID}.json`).status, 'complete');
  assert.equal(context.ledger.asksOn(DAY), 0);
  const half = askBody({receipt: {coverage: {etl: ETL, openai: {call: {http_status: 200}}, qwen: {call: null}}}});
  const paid = await ready(setup({objects: {'pending/1.json': askJob()}, runAsk: async () => half}));
  await paid.worker.sweep();
  await paid.worker.settled();
  assert.equal(paid.ledger.asksOn(DAY), 1);
  const unknown = await ready(setup({objects: {'pending/1.json': askJob()}, runAsk: async () => askBody({receipt: {}})}));
  await unknown.worker.sweep();
  await unknown.worker.settled();
  assert.equal(unknown.ledger.asksOn(DAY), 1, 'an unreadable receipt is counted');
});

function askWithoutCallRecords(openai, qwen) {
  return askBody({receipt: {coverage: {etl: ETL, openai: {status: openai, call: null}, qwen: {status: qwen, call: null}}}});
}

test('a model timeout still consumes the last daily slot even without a call record', async () => {
  const {worker, ledger, mailbox} = await ready(setup({
    objects: {'pending/1.json': askJob(), 'pending/2.json': askJob(UUID_B)},
    runAsk: async () => askWithoutCallRecords('unverified_worker_timeout', 'not_run_no_verified_selection'),
  }));
  for (let n = 1; n < ASK_DAILY_LIMIT; n += 1) ledger.claim('prior-' + n, DAY);
  await worker.sweep();
  await worker.settled();
  assert.equal(mailbox.object(`results/${UUID}.json`).status, 'complete');
  assert.equal(mailbox.object(`results/${UUID_B}.json`).code, 'limit');
});

test('an uncertain ask cannot run twice when its result is lost across UTC midnight', async () => {
  const midnight = Date.parse('2026-12-11T00:00:00Z');
  const created = midnight - 4000;
  let calls = 0;
  const {worker, ledger, mailbox, clock} = await ready(setup({
    objects: {'pending/1.json': askJob(UUID, {created}), 'pending/2.json': askJob(UUID_B, {created})},
    runAsk: async () => {
      if (++calls > 1) return askBody();
      clock.t += 22000;
      return askWithoutCallRecords('unverified_worker_timeout', 'not_run_no_verified_selection');
    },
  }));
  clock.t = created;
  const write = mailbox.write.bind(mailbox);
  mailbox.write = async (path, ...args) => {
    if (path === `results/${UUID}.json` && calls === 1) throw new Error('write failed');
    return write(path, ...args);
  };
  await worker.sweep();
  await worker.settled();
  assert.equal(mailbox.object(`results/${UUID_B}.json`).status, 'complete');
  clock.t += 30000;
  await worker.sweep();
  await worker.settled();
  assert.equal(calls, 2);
  assert.equal(mailbox.object(`results/${UUID}.json`).code, 'interrupted');
  assert.equal(ledger.asksOn(DAY), 1);
  assert.equal(ledger.asksOn('2026-12-11'), 1);
});

test('only confirmed skips release a slot, and uncertain calls cannot be replayed', async () => {
  for (const [openai, qwen, expected] of [
    ['no_eligible_excerpts', 'not_run_no_verified_selection', 0],
    ['unverified_missing_key', 'not_run_no_verified_selection', 0],
    ['unverified_configuration', 'not_run_no_verified_selection', 0],
    ['unverified_worker_timeout', 'not_run_no_verified_selection', 1],
    ['unverified_worker_failure', 'not_run_no_verified_selection', 1],
    ['not_run', 'unverified_worker_timeout', 1],
    [undefined, 'not_run', 1],
    ['not_run', undefined, 1],
  ]) {
    const {worker, ledger, mailbox} = await ready(setup({
      objects: {'pending/1.json': askJob()}, runAsk: async () => askWithoutCallRecords(openai, qwen),
    }));
    await worker.sweep();
    await worker.settled();
    assert.equal(ledger.asksOn(DAY), expected, `${openai} / ${qwen}`);
    if (expected) {
      // A lost result must not cause another call for the same request.
      await mailbox.del(`results/${UUID}.json`);
      mailbox.put('pending/1.json', askJob());
      await worker.sweep();
      await worker.settled();
      assert.equal(mailbox.object(`results/${UUID}.json`).code, 'interrupted');
    }
  }
});

test('an ask must identify both parts of the active snapshot', async () => {
  for (const etl of [{...ETL, run_id: 'other'}, {...ETL, namespace: 'other'}, undefined]) {
    const {worker, mailbox} = await ready(setup({
      objects: {'pending/1.json': askJob()}, runAsk: async () => askBody({receipt: {coverage: {etl}}}),
    }));
    await worker.sweep();
    await worker.settled();
    assert.equal(mailbox.object(`results/${UUID}.json`).code, 'unavailable');
  }
});

test('undated excerpts cannot be used as DART evidence', () => {
  for (const field of ['citations', 'mitigations', 'retrieved_sources', 'verified_evidence']) {
    for (const source of [{}, {published_at: null}]) {
      assert.equal(laterPublication({[field]: [source]}, '2023-08-18'), true);
    }
    assert.equal(laterPublication({[field]: []}, '2023-08-18'), false);
  }
});

test('the cut-off also applies to DART excerpts in the receipt', async () => {
  for (const [day, expected] of [['2019-07-10', 'complete'], ['2019-07-11', 'error'], ['2019-02-30', 'error']]) {
    const openai = {verified_evidence: [{published_at: day}]};
    const {worker, mailbox} = await ready(setup({
      objects: {'pending/1.json': askJob()}, runAsk: async () => askBody({receipt: {coverage: {etl: ETL, openai}}}),
    }));
    await worker.sweep();
    await worker.settled();
    assert.equal(mailbox.object(`results/${UUID}.json`).status, expected, day);
  }
});

test('a failing or invalid ask stores an unavailable error', async () => {
  const jobs = [
    [askJob(), async () => { throw new Error('python traceback with internals'); }],
    [askJob(UUID, {input: {company: '다른기업', cutoff: '2019-07-10', question: 'q'}}), null],
    [askJob(UUID, {input: {company: '신라젠', cutoff: '2019-02-30', question: 'q'}}), null],
    [askJob(UUID, {input: {company: '신라젠', cutoff: '2019-07-10', question: 'q', extra: 1}}), null],
    [askJob(UUID, {kind: 'other'}), null],
    [askJob(UUID), async () => askBody({as_of: '2019-07-11'})],
    [askJob(UUID), async () => 'text'],
  ];
  for (const [job, runAsk] of jobs) {
    const context = await ready(setup({objects: {'pending/1.json': job}, ...(runAsk ? {runAsk} : {})}));
    await context.worker.sweep();
    await context.worker.settled();
    const stored = context.mailbox.object(`results/${UUID}.json`);
    assert.deepEqual([stored.status, stored.code], ['error', 'unavailable'], JSON.stringify(job));
    assert.doesNotMatch(JSON.stringify(stored), /traceback/);
    if (!runAsk) assert.deepEqual(context.asked, []);
  }
});

test('a pending job with an unusable id is dropped', async () => {
  const context = await ready(setup({objects: {'pending/1.json': askJob('../state/snapshot'), 'pending/2.json': 'text'}}));
  await context.worker.sweep();
  await context.worker.settled();
  assert.deepEqual(context.mailbox.paths('pending/'), []);
  assert.deepEqual(context.mailbox.writes, []);
  assert.deepEqual(context.asked, []);
});

test('a legacy job without kind still uses the legacy runner and shapes', async () => {
  const job = {id: UUID, created: T, input: {company: '신라젠', cutoff: '2019-07-10', question: ' 조건은? '}};
  const context = await ready(setup({objects: {'pending/1.json': job}}));
  await context.worker.sweep();
  await context.worker.settled();
  assert.deepEqual(context.legacy, [{company: '신라젠', cutoff: '2019-07-10', question: '조건은?'}]);
  assert.deepEqual(context.asked, []);
  assert.deepEqual(context.mailbox.object(`results/${UUID}.json`), {status: 'complete', cards: [], receipt: {}, warnings: []});
  assert.equal(context.ledger.asksOn(DAY), 1);
  const failing = await ready(setup({objects: {'pending/1.json': job}, runLegacy: async () => { throw new Error('down'); }}));
  await failing.worker.sweep();
  await failing.worker.settled();
  assert.deepEqual(failing.mailbox.object(`results/${UUID}.json`),
    {status: 'error', error: '현재 원문 분석에 연결하지 못했습니다. 잠시 후 다시 시도하세요.'});
  const invalid = await ready(setup({objects: {'pending/1.json': {...job, input: {company: '없는 기업', cutoff: 'x', question: ''}}}}));
  await invalid.worker.sweep();
  await invalid.worker.settled();
  assert.equal(invalid.mailbox.object(`results/${UUID}.json`).status, 'error');
  assert.deepEqual(invalid.legacy, []);
});

test('legacy jobs are served even before any state is published', async () => {
  const job = {id: UUID, created: T, input: {company: '신라젠', cutoff: '2019-07-10', question: 'q'}};
  const context = setup({objects: {'pending/1.json': job}, routes: {'/ready': () => null}});
  await context.worker.tick();
  await context.worker.settled();
  assert.equal(context.mailbox.object(`results/${UUID}.json`).status, 'complete');
  const ask = setup({objects: {'pending/1.json': askJob()}, routes: {'/ready': () => null}});
  await ask.worker.tick();
  await ask.worker.settled();
  assert.equal(ask.mailbox.object(`results/${UUID}.json`).code, 'unavailable');
});

test('expired, over-limit and repeated asks are answered without running', async () => {
  const expired = await ready(setup({objects: {'pending/1.json': askJob(UUID, {created: T - 180001})}}));
  await expired.worker.sweep();
  await expired.worker.settled();
  assert.deepEqual(expired.mailbox.object(`results/${UUID}.json`),
    {status: 'error', code: 'expired', error: '분석 서버 대기 시간이 지났습니다. 다시 요청하세요.'});
  assert.equal(expired.ledger.asksOn(DAY), 0);

  const limited = await ready(setup({objects: {'pending/1.json': askJob()}}));
  assert.equal(ASK_DAILY_LIMIT, 80);
  for (let n = 0; n < ASK_DAILY_LIMIT; n += 1) limited.ledger.claim('other-' + n, DAY);
  await limited.worker.sweep();
  await limited.worker.settled();
  assert.deepEqual(limited.mailbox.object(`results/${UUID}.json`),
    {status: 'error', code: 'limit', error: '오늘의 공개 분석 한도에 도달했습니다. UTC 자정 이후 다시 이용하세요.'});

  const repeated = await ready(setup({objects: {'pending/1.json': askJob()}}));
  repeated.ledger.claim(UUID, DAY);
  await repeated.worker.sweep();
  await repeated.worker.settled();
  assert.deepEqual(repeated.mailbox.object(`results/${UUID}.json`),
    {status: 'error', code: 'interrupted', error: '이전 실행이 중단되었습니다. 새 질문으로 다시 시도하세요.'});

  const legacyExpired = await ready(setup({objects: {'pending/1.json': {id: UUID, created: T - 180001, input: {}}}}));
  await legacyExpired.worker.sweep();
  await legacyExpired.worker.settled();
  assert.deepEqual(legacyExpired.mailbox.object(`results/${UUID}.json`),
    {status: 'error', error: '분석 서버 대기 시간이 지났습니다. 다시 요청하세요.'});

  for (const context of [expired, limited, repeated]) {
    assert.deepEqual(context.asked, []);
    assert.equal(context.mailbox.object('pending/1.json'), null);
  }
});

test('a job that already has a result is only removed', async () => {
  const done = {status: 'complete', v: 2, body: {}};
  const context = await ready(setup({objects: {'pending/1.json': askJob(), [`results/${UUID}.json`]: done}}));
  await context.worker.sweep();
  await context.worker.settled();
  assert.deepEqual(context.asked, []);
  assert.deepEqual(context.mailbox.object(`results/${UUID}.json`), done);
  assert.equal(context.mailbox.object('pending/1.json'), null);
});

test('asks run one at a time and reads continue meanwhile', async () => {
  let release;
  const running = [];
  const runAsk = input => new Promise(resolve => { running.push(input); release = () => resolve(askBody()); });
  const context = await ready(setup({objects: {'pending/1.json': askJob(UUID), 'pending/2.json': askJob(UUID_B)}, runAsk}));
  const {worker, mailbox} = context;
  await worker.sweep();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(running.length, 1, 'single flight');
  const params = {company: '태영건설', bucket: 'none'};
  const [path, job] = readJob('workspace', params);
  mailbox.store.delete(cacheOf('workspace', params));
  mailbox.put(path, job);
  await worker.sweep();
  assert.equal(mailbox.object(cacheOf('workspace', params)).status, 200, 'the read was served while the ask is in flight');
  assert.equal(running.length, 1);
  assert.equal(await worker.tick(), 1800, 'stay hot while an ask is running');
  release();
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  release();
  await worker.settled();
  await worker.tick();
  await worker.settled();
  assert.equal(running.length, 2);
  assert.equal(mailbox.object(`results/${UUID}.json`).status, 'complete');
  assert.equal(mailbox.object(`results/${UUID_B}.json`).status, 'complete');
  assert.deepEqual(mailbox.paths('pending/'), []);
});

test('the heartbeat refreshes seen_at, follows a new run and stays silent when the API is down', async () => {
  const context = await ready(setup());
  const {worker, mailbox, loopback, clock} = context;
  clock.t += 300000;
  assert.equal(await worker.heartbeat(), true);
  assert.deepEqual(mailbox.writes, [{path: 'state/snapshot.json', replace: true, ttlDays: 2}]);
  assert.equal(mailbox.object('state/snapshot.json').seen_at, T + 300000);
  assert.equal(mailbox.object('state/snapshot.json').rev, REV);
  assert.deepEqual(loopback.calls, ['/ready']);

  mailbox.writes.length = 0;
  loopback.routes['/ready'] = () => null;
  clock.t += 300000;
  assert.equal(await worker.heartbeat(), false);
  assert.deepEqual(mailbox.writes, []);
  assert.equal(mailbox.object('state/snapshot.json').seen_at, T + 300000);

  loopback.routes['/ready'] = () => ({status: 'ready', namespace: 'ns', run_id: 'run-2'});
  loopback.routes['/api/v1/companies'] = () => ({snapshot: {namespace: 'ns', run_id: 'run-2', document_count: 5, capture_count: 6},
    companies: [{name: '신라젠'}]});
  switchScreenerRun(loopback, 'run-2');
  assert.equal(await worker.heartbeat(), true);
  const state = mailbox.object('state/snapshot.json');
  assert.equal(state.run_id, 'run-2');
  assert.notEqual(state.rev, REV);
  assert.deepEqual(state.companies, ['신라젠']);
  assert.ok(worker.warmQueue().length > 0, 'the new revision is prewarmed');
});

test('tick publishes on start, sweeps on a new signal and paces the loop', async () => {
  const context = setup();
  const {worker, mailbox, loopback, clock} = context;
  assert.equal(await worker.tick(), 50, 'keep going while prewarm work remains');
  assert.equal(mailbox.object('state/snapshot.json').rev, REV);
  while (worker.warmQueue().length) await worker.tick();
  assert.equal(mailbox.paths(`cache/${REV}/`).length, 14);
  assert.equal(await worker.tick(), 30000, 'idle');

  const params = {scope: 'verified', bucket: 'none', conditions: ['cb'], min_matches: 2};
  const [path, job] = readJob('screener', params);
  mailbox.put(path, job);
  assert.equal(await worker.tick(), 30000, 'no new signal, no listing');
  assert.equal(mailbox.object(path) !== null, true);
  mailbox.put('signal.json', {id: 'r.x', at: clock.t});
  assert.equal(await worker.tick(), 1800, 'hot after a job');
  assert.equal(mailbox.object(cacheOf('screener', params)).status, 200);
  clock.t += 119000;
  assert.equal(await worker.tick(), 1800);
  clock.t += 2000;
  assert.equal(await worker.tick(), 30000);

  mailbox.put(path, job);
  mailbox.store.delete(cacheOf('screener', params));
  clock.t += 3600000;
  loopback.calls.length = 0;
  await worker.tick();
  assert.equal(mailbox.object(cacheOf('screener', params)).status, 200, 'the hourly sweep finds jobs without a signal');
  assert.deepEqual(loopback.calls.slice(0, 3), ['/ready', '/api/v1/companies', '/api/v1/boundaries'], 'hourly republication');
  assert.equal(mailbox.object('state/snapshot.json').seen_at, clock.t);

  const seen = mailbox.object('state/snapshot.json').seen_at;
  clock.t += 300000;
  await worker.tick();
  assert.equal(mailbox.object('state/snapshot.json').seen_at, seen + 300000, 'five minute heartbeat');
});

test('the sqlite ledger keeps both allowances per UTC day', () => {
  const ledger = createLedger(new DatabaseSync(':memory:'));
  assert.equal(ledger.claim('a', '2026-12-09'), true);
  assert.equal(ledger.claim('a', '2026-12-10'), false);
  assert.equal(ledger.claim('b', '2026-12-10'), true);
  assert.equal(ledger.asksOn('2026-12-10'), 1);
  ledger.release('b');
  assert.equal(ledger.asksOn('2026-12-10'), 0);
  ledger.countRead('2026-12-09');
  ledger.countRead('2026-12-10');
  ledger.countRead('2026-12-10');
  assert.equal(ledger.readsOn('2026-12-10'), 2);
  ledger.prune('2026-12-10');
  assert.equal(ledger.asksOn('2026-12-09'), 0);
  assert.equal(ledger.readsOn('2026-12-09'), 0);
  assert.equal(ledger.readsOn('2026-12-10'), 2);
  assert.equal(ledger.claim('a', '2026-12-10'), true, 'only ids before the supplied retention day are pruned');
});

// The filesystem mailbox stands in for the Blob store in the local simulator; it must behave the same way.
import {mkdtempSync, rmSync, readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {CONFLICT} from '../vercel/lib/v1.mjs';
import {createFsMailbox} from '../dev/fs-mailbox.mjs';

function temporaryMailbox(t) {
  const directory = mkdtempSync(join(tmpdir(), 'riskgraph-mailbox-'));
  t.after(() => rmSync(directory, {recursive: true, force: true}));
  return {directory, mailbox: createFsMailbox(directory)};
}

test('filesystem mailbox reads, writes, lists and deletes like the Blob mailbox', async t => {
  const {mailbox} = temporaryMailbox(t);
  assert.equal(await mailbox.read('state/snapshot.json'), null);
  await mailbox.write('rq/abc/k1.json', {n: 1});
  await mailbox.write('rq/abc/k2.json', {n: 2});
  await mailbox.write('rq/abd/k3.json', {n: 3});
  await mailbox.write('pending/88.json', {text: '한글'});
  assert.deepEqual(await mailbox.read('pending/88.json'), {text: '한글'});
  const listed = await mailbox.list({prefix: 'rq/abc/', limit: 100});
  assert.deepEqual(listed.blobs.map(item => item.pathname), ['rq/abc/k1.json', 'rq/abc/k2.json']);
  assert.equal(listed.hasMore, false);
  assert.ok(listed.blobs[0].uploadedAt instanceof Date);
  const limited = await mailbox.list({prefix: 'rq/', limit: 2});
  assert.deepEqual([limited.blobs.length, limited.hasMore], [2, true]);
  assert.deepEqual((await mailbox.list({prefix: 'none/'})).blobs, []);
  await mailbox.del('rq/abc/k1.json');
  await mailbox.del('rq/abc/k1.json');
  await mailbox.del(['rq/abc/k2.json', 'rq/abd/k3.json']);
  assert.deepEqual((await mailbox.list({prefix: 'rq/'})).blobs, []);
});

test('filesystem mailbox refuses to overwrite unless asked', async t => {
  const {mailbox, directory} = temporaryMailbox(t);
  await mailbox.write('pending/1.json', {id: 'first'});
  await assert.rejects(mailbox.write('pending/1.json', {id: 'second'}), error => CONFLICT.test(error.message));
  assert.deepEqual(await mailbox.read('pending/1.json'), {id: 'first'});
  await mailbox.write('signal.json', {id: 'a'}, true);
  await mailbox.write('signal.json', {id: 'b'}, true, 2);
  assert.deepEqual(await mailbox.read('signal.json'), {id: 'b'});
  const racers = await Promise.allSettled(Array.from({length: 8}, (_, n) => mailbox.write('pending/2.json', {n})));
  assert.equal(racers.filter(outcome => outcome.status === 'fulfilled').length, 1);
  assert.deepEqual((await mailbox.list({prefix: ''})).blobs.map(item => item.pathname), ['pending/1.json', 'pending/2.json', 'signal.json']);
  assert.deepEqual(readdirSync(join(directory, '.incoming')), [], 'no temporary file is left behind');
});

test('filesystem mailbox keeps every path inside its directory', async t => {
  const {mailbox} = temporaryMailbox(t);
  for (const path of ['../escape.json', '/etc/passwd', 'a/../../b.json', 'a//b.json', '', 'a/./b.json', '.incoming/x.json', 'a\\b.json', 7]) {
    await assert.rejects(mailbox.write(path, {}), /invalid mailbox path/, String(path));
    await assert.rejects(mailbox.read(path), /invalid mailbox path/, String(path));
  }
  assert.throws(() => createFsMailbox(''), /mailbox directory/);
});

test('a job whose result cannot be stored is retried after a pause, not in a tight loop', async () => {
  const context = await ready(setup({objects: {'pending/1.json': askJob()}}));
  const {worker, mailbox, asked, clock} = context;
  const write = mailbox.write.bind(mailbox);
  let broken = true;
  mailbox.write = async (path, ...rest) => {
    if (broken && path.startsWith('results/')) throw new Error('storage down');
    return write(path, ...rest);
  };
  let listings = 0;
  const list = mailbox.list.bind(mailbox);
  mailbox.list = async options => { if (options.prefix === 'pending/') listings += 1; return list(options); };
  await worker.tick();
  await worker.settled();
  assert.equal(asked.length, 1);
  assert.equal(listings, 1);
  await worker.tick();
  await worker.settled();
  await worker.tick();
  assert.equal(listings, 1, 'no immediate rescan after a failure');
  broken = false;
  clock.t += 30000;
  await worker.tick();
  await worker.settled();
  assert.equal(listings, 2);
  assert.equal(asked.length, 1, 'the paid call is never repeated');
  assert.equal(mailbox.object(`results/${UUID}.json`).code, 'interrupted');
  assert.deepEqual(mailbox.paths('pending/'), []);
});

test('a queued read that is not JSON is deleted and the rest of the queue is still served', async () => {
  const context = await ready(setup());
  const {mailbox, worker, loopback} = context;
  const poison = `rq/${REV}/${'0'.repeat(32)}.json`;
  mailbox.store.set(poison, '{"v":2,');
  const params = {scope: 'verified', bucket: '2019-03-21', conditions: ['cb'], min_matches: 2};
  const [path, job] = readJob('screener', params);
  mailbox.put(path, job);
  await worker.sweep();
  assert.deepEqual(mailbox.paths('rq/'), []);
  assert.equal(mailbox.object(cacheOf('screener', params)).status, 200);
  assert.equal(loopback.calls.length, 1);
});

test('a pending job that is not JSON is deleted and the next ask still runs', async () => {
  const context = await ready(setup());
  const {mailbox, worker, asked} = context;
  mailbox.store.set('pending/1.json', '{"id":');
  mailbox.put('pending/2.json', askJob());
  await worker.sweep();
  await worker.settled();
  assert.deepEqual(mailbox.paths('pending/'), []);
  assert.equal(asked.length, 1);
  assert.equal(mailbox.object(`results/${UUID}.json`).status, 'complete');
});
