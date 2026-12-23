import {test} from 'node:test';
import assert from 'node:assert/strict';
import {
  SCHEMA, CONFLICT, ALLOWED_FIELDS, revision, validDay, bucket, bucketDay, requestKey, parseRead, parseAsk,
  canonicalParams, validState, project, createHandlers,
} from './lib/v1.mjs';

const T = Date.UTC(2026, 11, 10, 9, 0, 0);
const REV = '0123456789abcdef';
const UUID = '11111111-2222-4333-8444-555555555555';
const NO_STORE = 'private, no-store';

function snapshot(patch = {}) {
  return {
    v: 2, rev: REV, namespace: 'ns', run_id: 'run-1', document_count: 33, capture_count: 40,
    companies: ['신라젠', '태영건설'], codes: ['cb', 'rights', 'owner'],
    boundaries: {verified: ['2019-03-21', '2019-07-10', '2023-10-18'], market: ['2023-08-18', '2023-08-21', '2023-09-01']},
    seen_at: T, ...patch,
  };
}

function fakeMailbox(initial = {}) {
  const store = new Map(Object.entries(initial).map(([path, value]) => [path, JSON.stringify(value)]));
  const writes = [];
  return {
    store, writes, failRead: null, failWrite: null,
    object(path) { return store.has(path) ? JSON.parse(store.get(path)) : null; },
    paths(prefix) { return [...store.keys()].filter(path => path.startsWith(prefix)).sort(); },
    async read(path) {
      if (this.failRead?.(path)) throw new Error('storage down');
      return this.object(path);
    },
    async write(path, value, replace = false, ttlDays = 1) {
      if (this.failWrite?.(path)) throw new Error('storage down');
      if (!replace && store.has(path)) throw new Error('Vercel Blob: This blob already exists, use allowOverwrite: true');
      writes.push({path, replace, ttlDays});
      store.set(path, JSON.stringify(value));
    },
  };
}

function setup({state = snapshot(), objects = {}, clock = {t: T}} = {}) {
  const mailbox = fakeMailbox(state ? {'state/snapshot.json': state, ...objects} : objects);
  const handlers = createHandlers({mailbox, now: () => clock.t, uuid: () => UUID});
  return {mailbox, handlers, clock};
}

async function call(handler, {method = 'GET', query = {}, body, headers} = {}) {
  const out = {status: null, headers: {}, body: undefined, ended: false};
  const res = {
    setHeader(name, value) { out.headers[name.toLowerCase()] = String(value); return res; },
    status(code) { out.status = code; return res; },
    json(value) { out.body = JSON.parse(JSON.stringify(value)); out.ended = true; return res; },
    end() { out.ended = true; return res; },
  };
  const posted = method === 'POST' ? {'content-type': 'application/json'} : {};
  await handler({method, query, body, headers: headers ?? posted}, res);
  assert.equal(out.ended, true, 'the handler must finish the response');
  assert.equal(out.headers['cache-control'], NO_STORE, 'every response is private, no-store');
  return out;
}

function envelope(route, params, patch = {}) {
  return {v: 2, key: requestKey(route, params), rev: REV, route, params, status: 200, body: {}, ...patch};
}
const cachePath = (route, params) => `cache/${REV}/${requestKey(route, params)}.json`;
const queuePath = (route, params) => `rq/${REV}/${requestKey(route, params)}.json`;

test('calendar days accept real dates between 1900 and 2100 only', () => {
  for (const day of ['1900-01-01', '2019-07-10', '2024-02-29', '2100-12-31']) assert.equal(validDay(day), true, day);
  for (const day of ['2019-02-30', '2023-02-29', '0000-01-01', '1899-12-31', '2101-01-01', '2019-7-10', '2019-07-10T00:00',
    ' 2019-07-10', '2019-13-01', '2019-00-10', '2019-01-00', '', null, 20190710, ['2019-07-10']]) {
    assert.equal(validDay(day), false, String(day));
  }
});

test('bucket picks the greatest boundary on or before the day', () => {
  const days = ['2019-03-21', '2019-07-10', '2023-10-18'];
  assert.equal(bucket('2019-03-20', days), 'none');
  assert.equal(bucket('2019-03-21', days), '2019-03-21');
  assert.equal(bucket('2019-07-09', days), '2019-03-21');
  assert.equal(bucket('2019-07-10', days), '2019-07-10');
  assert.equal(bucket('2023-10-18', days), '2023-10-18');
  assert.equal(bucket('2100-12-31', days), '2023-10-18');
  assert.equal(bucket('2019-07-10', []), 'none');
});

test('bucket day of "none" is the day before the first boundary', () => {
  assert.equal(bucketDay('2019-07-10', ['2019-03-21', '2019-07-10']), '2019-07-10');
  assert.equal(bucketDay('none', ['2019-03-01', '2019-07-10']), '2019-02-28');
  assert.equal(bucketDay('none', ['2020-01-01']), '2019-12-31');
  assert.equal(bucketDay('none', []), '1900-01-01');
  assert.equal(bucketDay('2019-03-02', ['2019-03-01']), null);
});

test('revision follows the contract formula and reacts to every component', () => {
  const base = {namespace: 'ns', run_id: 'run-1', index_fetched_at: '2026-12-01T00:00:00Z', index_row_count: 1972};
  assert.match(revision(base), /^[0-9a-f]{16}$/);
  assert.equal(revision(base), revision({...base}));
  assert.equal(typeof SCHEMA, 'string');
  for (const patch of [{namespace: 'other'}, {run_id: 'run-2'}, {index_fetched_at: 'x'}, {index_row_count: 1973}]) {
    assert.notEqual(revision({...base, ...patch}), revision(base));
  }
});

test('keys are stable and change with route, bucket, scope, conditions and min_matches', () => {
  const screener = {scope: 'verified', bucket: '2019-07-10', conditions: ['cb', 'rights'], min_matches: 1};
  const key = requestKey('screener', screener);
  assert.match(key, /^[0-9a-f]{32}$/);
  assert.equal(key, requestKey('screener', {...screener}));
  assert.equal(key, '543fa59f234625d0e9f34d6b31dacd14', 'pinned value guards the hashing recipe');
  const others = [
    requestKey('workspace', screener),
    requestKey('screener', {...screener, bucket: '2019-03-21'}),
    requestKey('screener', {...screener, scope: 'market'}),
    requestKey('screener', {...screener, conditions: ['cb']}),
    requestKey('screener', {...screener, min_matches: 2}),
    requestKey('companies', {}),
    requestKey('cases', {}),
  ];
  assert.equal(new Set([key, ...others]).size, others.length + 1);
  assert.notEqual(requestKey('workspace', {company: '신라젠', bucket: 'none'}),
    requestKey('workspace', {company: '태영건설', bucket: 'none'}));
});

test('read validation table', () => {
  const state = snapshot();
  const rejected = [
    ['companies', {x: '1'}],
    ['cases', {as_of: '2019-07-10'}],
    ['workspace', {}],
    ['workspace', {company: '신라젠'}],
    ['workspace', {company: '신라젠', as_of: '2019-02-30'}],
    ['workspace', {company: '신라젠', as_of: '0000-01-01'}],
    ['workspace', {company: '신라젠', as_of: '2019-07-10', extra: '1'}],
    ['workspace', {company: '없는기업', as_of: '2019-07-10'}],
    ['workspace', {company: ['신라젠', '태영건설'], as_of: '2019-07-10'}],
    ['workspace', {company: '신라젠', as_of: ['2019-07-10', '2019-07-11']}],
    ['workspace', {company: '__proto__', as_of: '2019-07-10'}],
    ['screener', {}],
    ['screener', {as_of: '2019-07-10', limit: '100'}],
    ['screener', {as_of: '2019-07-10', scope: 'all'}],
    ['screener', {as_of: '2019-07-10', conditions: 'cb,unknown'}],
    ['screener', {as_of: '2019-07-10', conditions: 'c'.repeat(401)}],
    ['screener', {as_of: '2019-07-10', min_matches: '-1'}],
    ['screener', {as_of: '2019-07-10', min_matches: '21'}],
    ['screener', {as_of: '2019-07-10', min_matches: '1.5'}],
    ['screener', {as_of: '2019-07-10', min_matches: 'one'}],
    ['screener', {as_of: '2019-07-10', min_matches: ''}],
    ['screener', {as_of: '2019-07-10', company: '신라젠'}],
    ['unknown', {}],
  ];
  for (const [route, query] of rejected) {
    assert.throws(() => parseRead(route, query, state), {name: 'ValidationError'}, JSON.stringify([route, query]));
  }
  assert.deepEqual(parseRead('companies', {}, state), {params: {}, as_of: null});
  assert.deepEqual(parseRead('cases', {}, state), {params: {}, as_of: null});
  for (const limit of ['0', '20']) {
    assert.equal(parseRead('screener', {as_of: '2019-07-10', min_matches: limit}, state).params.min_matches, Number(limit));
  }
});

test('company spellings normalise to one key', () => {
  const state = snapshot();
  const exact = parseRead('workspace', {company: '신라젠', as_of: '2019-07-10'}, state);
  assert.deepEqual(exact, {params: {company: '신라젠', bucket: '2019-07-10'}, as_of: '2019-07-10'});
  assert.deepEqual(Object.keys(exact.params), ['company', 'bucket']);
  for (const spelling of ['신라젠'.normalize('NFD'), '  신라젠\t', ' ' + '신라젠'.normalize('NFD') + ' ']) {
    const parsed = parseRead('workspace', {company: spelling, as_of: '2019-07-10'}, state);
    assert.equal(requestKey('workspace', parsed.params), requestKey('workspace', exact.params));
  }
  const later = parseRead('workspace', {company: '신라젠', as_of: '2021-01-01'}, state);
  assert.equal(later.params.bucket, '2019-07-10');
  assert.equal(later.as_of, '2021-01-01');
  assert.equal(parseRead('workspace', {company: '신라젠', as_of: '2019-01-01'}, state).params.bucket, 'none');
});

test('condition lists normalise to catalogue order and one key', () => {
  const state = snapshot();
  const parse = query => parseRead('screener', {as_of: '2019-07-10', ...query}, state).params;
  const all = parse({});
  assert.deepEqual(all, {scope: 'verified', bucket: '2019-07-10', conditions: ['cb', 'rights', 'owner'], min_matches: 1});
  assert.deepEqual(Object.keys(all), ['scope', 'bucket', 'conditions', 'min_matches']);
  for (const query of [{conditions: ''}, {conditions: ' , '}, {conditions: 'owner,cb,rights'}, {scope: 'verified', min_matches: '1'},
    {conditions: 'cb,cb,owner,rights,owner'}, {min_matches: '01'}]) {
    assert.equal(requestKey('screener', parse(query)), requestKey('screener', all), JSON.stringify(query));
  }
  assert.deepEqual(parse({conditions: 'owner, cb,owner'}).conditions, ['cb', 'owner']);
  const market = parse({scope: 'market'});
  assert.equal(market.bucket, 'none', 'the market scope buckets on the market boundaries');
  assert.equal(parseRead('screener', {as_of: '2023-08-25', scope: 'market'}, state).params.bucket, '2023-08-21');
});

test('stored parameters are accepted only in canonical form', () => {
  const state = snapshot();
  const workspace = {company: '신라젠', bucket: '2019-07-10'};
  const screener = {scope: 'market', bucket: 'none', conditions: ['cb', 'owner'], min_matches: 0};
  assert.deepEqual(canonicalParams('workspace', workspace, state), workspace);
  assert.deepEqual(canonicalParams('screener', screener, state), screener);
  assert.deepEqual(canonicalParams('companies', {}, state), {});
  assert.deepEqual(canonicalParams('cases', {}, state), {});
  const refused = [
    ['ask', {}], ['companies', {a: 1}], ['cases', null], ['workspace', {company: '신라젠'}],
    ['workspace', {company: '신라젠', bucket: '2019-07-11'}], ['workspace', {company: '다른기업', bucket: 'none'}],
    ['workspace', {...workspace, extra: 1}], ['workspace', {company: ' 신라젠', bucket: 'none'}],
    ['screener', {...screener, bucket: '2019-07-10'}], ['screener', {...screener, conditions: ['owner', 'cb']}],
    ['screener', {...screener, conditions: ['cb', 'cb']}], ['screener', {...screener, conditions: []}],
    ['screener', {...screener, conditions: ['zz']}], ['screener', {...screener, min_matches: 21}],
    ['screener', {...screener, min_matches: '1'}], ['screener', {...screener, scope: 'x'}],
    ['screener', {...screener, limit: 500}],
  ];
  for (const [route, params] of refused) assert.equal(canonicalParams(route, params, state), null, JSON.stringify([route, params]));
});

test('ask validation trims the question and rejects everything outside the contract', () => {
  const state = snapshot();
  const good = {company: ' 신라젠 ', as_of: '2019-07-10', question: '  조건은?  '};
  assert.deepEqual(parseAsk(good, state), {company: '신라젠', as_of: '2019-07-10', question: '조건은?'});
  assert.equal(parseAsk({...good, question: 'q'.repeat(2000)}, state).question.length, 2000);
  const bad = [null, 'text', [], {...good, question: ' '}, {...good, question: 'q'.repeat(2001)}, {...good, question: 7},
    {...good, company: '다른 기업'}, {...good, as_of: '2019-02-30'}, {...good, cutoff: '2019-07-10'},
    {company: '신라젠', as_of: '2019-07-10'}, {...good, url: 'http://example.invalid'}];
  for (const body of bad) assert.throws(() => parseAsk(body, state), {name: 'ValidationError'}, JSON.stringify(body));
});

test('state objects are checked before use', () => {
  assert.equal(validState(snapshot()), true);
  for (const patch of [{v: 1}, {rev: 'short'}, {rev: '../../etc/passwd0'}, {companies: 'x'}, {companies: [1]}, {codes: null},
    {boundaries: {verified: ['2019-02-30'], market: []}}, {boundaries: {verified: []}}, {seen_at: 'now'}]) {
    assert.equal(validState(snapshot(patch)), false, JSON.stringify(patch));
  }
  assert.equal(validState(null), false);
});

test('projection keeps only the allow-listed top-level fields', () => {
  assert.deepEqual(Object.keys(ALLOWED_FIELDS).sort(), ['ask', 'cases', 'companies', 'screener', 'workspace']);
  assert.deepEqual(project('cases', {cases: [1], notice: 'n', debug: 'x'}), {cases: [1], notice: 'n'});
  assert.deepEqual(project('ask', {company: 'c', question: 'secret', cards: [], internal: 1}), {company: 'c', cards: []});
  assert.throws(() => project('nope', {}));
  assert.throws(() => project('cases', []));
});

test('a cached body answers 200 with as_of rewritten to the requested day', async () => {
  const params = {company: '신라젠', bucket: '2019-07-10'};
  const body = {company: '신라젠', as_of: '2019-07-10', snapshot: {}, coverage: {status: 'ok'}, documents: [], relations: [],
    evidence: {}, notices: [], leaked: 'no'};
  const {handlers, mailbox} = setup({objects: {[cachePath('workspace', params)]: envelope('workspace', params, {body})}});
  const out = await call(handlers.workspace, {query: {company: '신라젠', as_of: '2022-05-05'}});
  assert.equal(out.status, 200);
  assert.equal(out.body.as_of, '2022-05-05');
  assert.equal(out.body.coverage.status, 'ok');
  assert.equal('leaked' in out.body, false);
  assert.deepEqual(mailbox.writes, []);
});

test('companies and cases hits are served unchanged', async () => {
  const body = {snapshot: {run_id: 'run-1'}, companies: [{name: '신라젠', default_as_of: '2019-07-10'}]};
  const {handlers} = setup({objects: {[cachePath('companies', {})]: envelope('companies', {}, {body}),
    [cachePath('cases', {})]: envelope('cases', {}, {body: {cases: [], notice: 'n'}})}});
  assert.deepEqual((await call(handlers.companies)).body, body);
  assert.deepEqual((await call(handlers.cases)).body, {cases: [], notice: 'n'});
});

test('a miss answers 202, queues exactly one job and wakes the worker', async () => {
  const {handlers, mailbox} = setup();
  const params = {scope: 'verified', bucket: '2019-07-10', conditions: ['cb', 'rights', 'owner'], min_matches: 1};
  const key = requestKey('screener', params);
  const out = await call(handlers.screener, {query: {as_of: '2019-08-01'}});
  assert.equal(out.status, 202);
  assert.deepEqual(out.body, {id: `r.${REV}.${key}`, status: 'pending', retry_after_ms: 800});
  assert.deepEqual(mailbox.paths('rq/'), [queuePath('screener', params)]);
  assert.deepEqual(mailbox.object(queuePath('screener', params)), {v: 2, key, rev: REV, route: 'screener', params, created: T});
  assert.deepEqual(mailbox.writes.map(write => [write.path, write.replace]),
    [[queuePath('screener', params), false], ['signal.json', true]]);
  assert.equal(mailbox.object('signal.json').id, `r.${REV}.${key}`);
});

test('an identical second miss writes no second job', async () => {
  const {handlers, mailbox, clock} = setup();
  await call(handlers.cases);
  clock.t += 20000;
  const second = await call(handlers.cases);
  assert.equal(second.status, 202);
  assert.deepEqual(mailbox.paths('rq/'), [queuePath('cases', {})]);
  assert.equal(mailbox.writes.filter(write => write.path.startsWith('rq/')).length, 1);
  assert.equal(mailbox.object(queuePath('cases', {})).created, T);
});

test('polling the same miss within five seconds costs no further writes', async () => {
  const {handlers, mailbox, clock} = setup();
  await call(handlers.cases);
  const before = mailbox.writes.length;
  clock.t += 800;
  assert.equal((await call(handlers.cases)).status, 202);
  assert.equal(mailbox.writes.length, before);
  clock.t += 6000;
  assert.equal((await call(handlers.cases)).status, 202);
  assert.deepEqual(mailbox.writes.slice(before).map(write => write.path), ['signal.json']);
});

test('a cache object that does not match the request is a miss', async () => {
  const params = {company: '신라젠', bucket: '2019-07-10'};
  const mismatches = [{v: 1}, {key: 'f'.repeat(32)}, {rev: 'fedcba9876543210'}, {route: 'screener'},
    {params: {company: '태영건설', bucket: '2019-07-10'}}, {params: {bucket: '2019-07-10', company: '신라젠'}},
    {status: 500}, {body: 'text'}, {body: null}];
  for (const patch of mismatches) {
    const {handlers, mailbox} = setup({objects: {[cachePath('workspace', params)]: envelope('workspace', params, patch)}});
    const out = await call(handlers.workspace, {query: {company: '신라젠', as_of: '2019-07-10'}});
    assert.equal(out.status, 202, JSON.stringify(patch));
    assert.deepEqual(mailbox.paths('rq/'), [queuePath('workspace', params)]);
  }
});

test('a fresh error envelope answers 503 with its detail and an old one requeues', async () => {
  const failed = envelope('cases', {}, {status: 503, detail: '사례 데이터를 지금 준비할 수 없습니다.', at: T - 29000, body: undefined});
  const {handlers, mailbox, clock} = setup({objects: {[cachePath('cases', {})]: failed}});
  const fresh = await call(handlers.cases);
  assert.equal(fresh.status, 503);
  assert.deepEqual(fresh.body, {detail: '사례 데이터를 지금 준비할 수 없습니다.'});
  assert.deepEqual(mailbox.paths('rq/'), []);
  clock.t += 2000;
  const old = await call(handlers.cases);
  assert.equal(old.status, 202);
  assert.deepEqual(mailbox.paths('rq/'), [queuePath('cases', {})]);
});

test('missing, malformed or stale state answers 503', async () => {
  const missing = await call(setup({state: null}).handlers.companies);
  assert.equal(missing.status, 503);
  assert.deepEqual(missing.body, {detail: '분석 서버가 아직 준비되지 않았습니다.'});
  const malformed = await call(setup({state: snapshot({rev: 'x'})}).handlers.companies);
  assert.deepEqual([malformed.status, malformed.body.detail], [503, '분석 서버가 아직 준비되지 않았습니다.']);
  const stale = setup({state: snapshot({seen_at: T - 15 * 60000 - 1})});
  for (const [handler, request] of [[stale.handlers.companies, {}],
    [stale.handlers.ask, {method: 'POST', body: {company: '신라젠', as_of: '2019-07-10', question: 'q'}}]]) {
    const out = await call(handler, request);
    assert.equal(out.status, 503);
    assert.deepEqual(out.body, {detail: '분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요.'});
  }
  assert.deepEqual(stale.mailbox.writes, []);
  const edge = await call(setup({state: snapshot({seen_at: T - 15 * 60000})}).handlers.companies);
  assert.equal(edge.status, 202);
});

test('state is read once per fifteen seconds per instance', async () => {
  const {handlers, mailbox, clock} = setup();
  let reads = 0;
  const read = mailbox.read.bind(mailbox);
  mailbox.read = async path => { if (path === 'state/snapshot.json') reads += 1; return read(path); };
  await call(handlers.companies);
  clock.t += 14000;
  await call(handlers.cases);
  assert.equal(reads, 1);
  clock.t += 1500;
  await call(handlers.cases);
  assert.equal(reads, 2);
});

test('storage failures answer 503 without internals', async () => {
  const down = setup();
  down.mailbox.failRead = () => true;
  const state = await call(down.handlers.companies);
  assert.equal(state.status, 503);
  assert.doesNotMatch(JSON.stringify(state.body), /storage down/);
  const queue = setup();
  queue.mailbox.failWrite = path => path.startsWith('rq/');
  const out = await call(queue.handlers.companies);
  assert.equal(out.status, 503);
  assert.equal(typeof out.body.detail, 'string');
  const signal = setup();
  signal.mailbox.failWrite = path => path === 'signal.json';
  assert.equal((await call(signal.handlers.companies)).status, 202, 'a lost wake-up is recovered by the worker sweep');
});

test('read validation errors answer 422 with a detail and write nothing', async () => {
  const {handlers, mailbox} = setup();
  for (const [handler, query] of [[handlers.workspace, {company: '신라젠', as_of: '2019-02-30'}],
    [handlers.workspace, {company: '모르는기업', as_of: '2019-07-10'}], [handlers.screener, {as_of: '2019-07-10', limit: '5'}],
    [handlers.screener, {as_of: '2019-07-10', conditions: 'zz'}], [handlers.companies, {probe: '1'}]]) {
    const out = await call(handler, {query});
    assert.equal(out.status, 422, JSON.stringify(query));
    assert.equal(typeof out.body.detail, 'string');
  }
  assert.deepEqual(mailbox.writes, []);
});

test('ask queues a pending job of kind ask whose input uses cutoff', async () => {
  const {handlers, mailbox} = setup();
  const out = await call(handlers.ask, {method: 'POST', body: {company: '신라젠', as_of: '2019-07-10', question: ' 조건은? '}});
  assert.equal(out.status, 202);
  assert.deepEqual(out.body, {id: UUID, status: 'pending', retry_after_ms: 4000});
  const slot = Math.floor(T / 20000);
  assert.deepEqual(mailbox.object(`pending/${slot}.json`),
    {id: UUID, created: T, kind: 'ask', input: {company: '신라젠', cutoff: '2019-07-10', question: '조건은?'}});
  assert.deepEqual(mailbox.writes.map(write => [write.path, write.replace]), [[`pending/${slot}.json`, false], ['signal.json', true]]);
});

test('a taken ask slot answers 429 with Retry-After 20', async () => {
  const {handlers, mailbox, clock} = setup();
  const request = {method: 'POST', body: {company: '신라젠', as_of: '2019-07-10', question: 'q'}};
  await call(handlers.ask, request);
  clock.t += 5000;
  const out = await call(handlers.ask, request);
  assert.equal(out.status, 429);
  assert.equal(out.headers['retry-after'], '20');
  assert.deepEqual(out.body, {detail: '다른 분석을 접수했습니다. 20초 뒤 다시 시도하세요.'});
  assert.equal(mailbox.paths('pending/').length, 1);
  assert.match('Vercel Blob: This blob already exists', CONFLICT);
});

test('ask validation and storage failures', async () => {
  const {handlers, mailbox} = setup();
  const good = {company: '신라젠', as_of: '2019-07-10', question: 'q'};
  for (const body of [undefined, 'company=x', {...good, question: ''}, {...good, company: '없음'}, {...good, extra: 1},
    {...good, as_of: '2019-02-30'}]) {
    assert.equal((await call(handlers.ask, {method: 'POST', body})).status, 422, JSON.stringify(body));
  }
  const form = await call(handlers.ask, {method: 'POST', body: good, headers: {'content-type': 'application/x-www-form-urlencoded'}});
  assert.equal(form.status, 415);
  assert.deepEqual(mailbox.writes, []);
  mailbox.failWrite = path => path.startsWith('pending/');
  const out = await call(handlers.ask, {method: 'POST', body: good});
  assert.equal(out.status, 503);
  assert.equal(typeof out.body.detail, 'string');
});

test('result answers 400 for a bad id and 202 while pending', async () => {
  const {handlers} = setup({state: null});
  for (const body of [undefined, {}, {id: 7}, {id: 'ABCDEF01-2222-4333-8444-555555555555'}, {id: '../state/snapshot'},
    {id: UUID + '0'}]) {
    assert.equal((await call(handlers.result, {method: 'POST', body})).status, 400, JSON.stringify(body));
  }
  assert.equal((await call(handlers.result, {method: 'POST', body: {id: UUID, other: 1}})).status, 422);
  const pending = await call(handlers.result, {method: 'POST', body: {id: UUID}});
  assert.equal(pending.status, 202);
  assert.deepEqual(pending.body, {id: UUID, status: 'pending', retry_after_ms: 4000});
});

test('result answers 200 with the stored v2 body', async () => {
  const body = {company: '신라젠', as_of: '2019-07-10', display: 'cards', withheld_reason: null, cards: [{title: 't'}],
    warnings: [], summary: {eligible: 3}, receipt: {execution: {id: 'e'}}};
  const stored = {status: 'complete', v: 2, body: {...body, question: 'must not leave', internal: true}};
  const {handlers} = setup({state: null, objects: {[`results/${UUID}.json`]: stored}});
  const out = await call(handlers.result, {method: 'POST', body: {id: UUID}});
  assert.equal(out.status, 200);
  assert.deepEqual(out.body, body);
});

test('result maps error codes to 429 and 503', async () => {
  const cases = [
    [{status: 'error', code: 'limit', error: '오늘의 공개 분석 한도에 도달했습니다.'}, 429, '오늘의 공개 분석 한도에 도달했습니다.'],
    [{status: 'error', code: 'expired', error: '대기 시간이 지났습니다.'}, 503, '대기 시간이 지났습니다.'],
    [{status: 'error', code: 'interrupted', error: '중단되었습니다.'}, 503, '중단되었습니다.'],
    [{status: 'error', code: 'unavailable', error: '연결하지 못했습니다.'}, 503, '연결하지 못했습니다.'],
    [{status: 'error', error: '옛 형식 오류'}, 503, '옛 형식 오류'],
    [{status: 'complete', cards: []}, 503, null],
    [{status: 'error', code: 'limit', error: {nested: true}}, 429, null],
  ];
  for (const [stored, status, detail] of cases) {
    const {handlers} = setup({state: null, objects: {[`results/${UUID}.json`]: stored}});
    const out = await call(handlers.result, {method: 'POST', body: {id: UUID}});
    assert.equal(out.status, status, JSON.stringify(stored));
    if (detail) assert.equal(out.body.detail, detail);
    else assert.equal(typeof out.body.detail, 'string');
    if (status === 429) assert.match(out.headers['retry-after'], /^[1-9]\d*$/);
  }
  const down = setup({state: null});
  down.mailbox.failRead = () => true;
  assert.equal((await call(down.handlers.result, {method: 'POST', body: {id: UUID}})).status, 503);
});

test('wrong methods answer 405 with Allow', async () => {
  const {handlers, mailbox} = setup();
  for (const name of ['companies', 'workspace', 'screener', 'cases']) {
    for (const method of ['POST', 'PUT', 'DELETE', 'HEAD']) {
      const out = await call(handlers[name], {method, headers: {}});
      assert.deepEqual([out.status, out.headers.allow], [405, 'GET'], name + ' ' + method);
    }
  }
  for (const name of ['ask', 'result']) {
    const out = await call(handlers[name], {method: 'GET'});
    assert.deepEqual([out.status, out.headers.allow], [405, 'POST'], name);
  }
  assert.deepEqual(mailbox.writes, []);
});

test('state and cache writes are never issued by the functions', async () => {
  const {handlers, mailbox} = setup();
  await call(handlers.companies);
  await call(handlers.workspace, {query: {company: '신라젠', as_of: '2019-07-10'}});
  await call(handlers.ask, {method: 'POST', body: {company: '신라젠', as_of: '2019-07-10', question: 'q'}});
  for (const write of mailbox.writes) assert.match(write.path, /^(rq\/[0-9a-f]{16}\/[0-9a-f]{32}\.json|pending\/\d+\.json|signal\.json)$/);
});

test('each route file exports its handler and stays thin', async () => {
  const {readFile} = await import('node:fs/promises');
  for (const name of ['companies', 'workspace', 'screener', 'cases', 'ask', 'result']) {
    const module = await import(`./api/v1/${name}.js`);
    assert.equal(typeof module.default, 'function', name);
    const source = await readFile(new URL(`./api/v1/${name}.js`, import.meta.url), 'utf8');
    assert.match(source, new RegExp(`createHandlers\\(\\{mailbox, now: Date\\.now, uuid: randomUUID\\}\\)\\.${name};`));
    assert.ok(source.split('\n').length <= 7, name);
  }
});

test('nothing under deploy/vercel names the private host, a port, the worker or the simulator', async () => {
  const {readFile, readdir} = await import('node:fs/promises');
  const root = new URL('./', import.meta.url);
  const files = ['lib/v1.mjs', 'lib/mailbox.mjs', ...(await readdir(new URL('api/v1/', root))).map(name => 'api/v1/' + name)];
  assert.equal(files.length, 8);
  for (const file of files) {
    const source = await readFile(new URL(file, root), 'utf8');
    assert.doesNotMatch(source, /127\.0\.0\.1|localhost|18081|8600|8501|deploy\/wsl|deploy\/dev|\.\.\/wsl|\.\.\/dev|process\.env/, file);
  }
});

test('an unreadable request body is a client error, never an unhandled failure', async () => {
  const {handlers, mailbox} = setup();
  const broken = () => ({
    method: 'POST', query: {}, headers: {'content-type': 'application/json'},
    get body() { throw new Error('Invalid JSON'); },
  });
  const run = async handler => {
    const out = {headers: {}};
    const res = {
      setHeader(name, value) { out.headers[name.toLowerCase()] = String(value); return res; },
      status(code) { out.status = code; return res; },
      json(value) { out.body = value; return res; },
    };
    await handler(broken(), res);
    return out;
  };
  const asked = await run(handlers.ask);
  assert.deepEqual([asked.status, asked.headers['cache-control']], [422, NO_STORE]);
  const result = await run(handlers.result);
  assert.deepEqual([result.status, result.headers['cache-control']], [400, NO_STORE]);
  assert.deepEqual(mailbox.writes, []);
});

test('an unexpected failure inside a handler still answers 503 with no-store', async () => {
  const mailbox = fakeMailbox({'state/snapshot.json': snapshot()});
  const handlers = createHandlers({mailbox, now: () => T, uuid: () => { throw new Error('entropy /internal/path'); }});
  const out = await call(handlers.ask, {method: 'POST', body: {company: '신라젠', as_of: '2019-07-10', question: 'q'}});
  assert.equal(out.status, 503);
  assert.doesNotMatch(JSON.stringify(out.body), /internal/);
  const sync = createHandlers({mailbox: {read() { throw new Error('sync failure'); }}, now: () => T, uuid: () => UUID});
  for (const name of ['companies', 'result']) {
    const request = name === 'result' ? {method: 'POST', body: {id: UUID}} : {};
    assert.equal((await call(sync[name], request)).status, 503, name);
  }
});

test('identical concurrent misses cost one job write and one wake-up', async () => {
  const {handlers, mailbox} = setup();
  const store = mailbox.write.bind(mailbox);
  let attempts = 0;
  mailbox.write = async (...args) => {
    attempts += 1;
    await new Promise(resolve => setImmediate(resolve));
    return store(...args);
  };
  const params = {company: '신라젠', bucket: '2019-07-10'};
  const outs = await Promise.all(Array.from({length: 50}, () => call(handlers.workspace, {query: {company: '신라젠', as_of: '2019-07-10'}})));
  assert.deepEqual([...new Set(outs.map(out => out.status))], [202]);
  assert.equal(attempts, 2, 'one job write and one signal write, however many visitors miss together');
  assert.deepEqual(mailbox.writes.map(write => write.path), [queuePath('workspace', params), 'signal.json']);
});

test('a failed job write answers 503 to every waiting miss and the next request tries again', async () => {
  const {handlers, mailbox, clock} = setup();
  mailbox.failWrite = path => path.startsWith('rq/');
  const outs = await Promise.all(Array.from({length: 5}, () => call(handlers.cases)));
  assert.deepEqual([...new Set(outs.map(out => out.status))], [503]);
  mailbox.failWrite = null;
  clock.t += 100;
  assert.equal((await call(handlers.cases)).status, 202);
  assert.deepEqual(mailbox.paths('rq/'), [queuePath('cases', {})]);
});

test('a state stamped far in the future is not trusted, a small clock difference is', async () => {
  const ahead = await call(setup({state: snapshot({seen_at: T + 15 * 60000 + 1})}).handlers.companies);
  assert.equal(ahead.status, 503);
  assert.deepEqual(ahead.body, {detail: '분석 서버가 응답하지 않습니다. 잠시 후 다시 시도하세요.'});
  const skewed = await call(setup({state: snapshot({seen_at: T + 60000})}).handlers.companies);
  assert.equal(skewed.status, 202);
});

test('a cache object that is not JSON is a miss and is queued for recomputation', async () => {
  const {handlers, mailbox} = setup();
  const read = mailbox.read.bind(mailbox);
  mailbox.read = async path => {
    if (path.startsWith('cache/')) throw new SyntaxError('Unexpected end of JSON input');
    return read(path);
  };
  const out = await call(handlers.cases);
  assert.equal(out.status, 202);
  assert.deepEqual(mailbox.paths('rq/'), [queuePath('cases', {})]);
});

test('bucket agrees with the Python bucket_day on the shared vector', () => {
  // The same days and expectations are asserted for bucket_day in tests/unit/test_workspace.py.
  const days = ['2023-01-05', '2023-01-10', '2023-02-01', '2023-02-15', '2023-02-20', '2023-03-01'];
  assert.equal(bucket('2023-01-04', days), 'none');
  assert.equal(bucket('2023-01-05', days), '2023-01-05');
  assert.equal(bucket('2023-01-09', days), '2023-01-05');
  assert.equal(bucket('2023-02-28', days), '2023-02-20');
  assert.equal(bucket('2099-12-31', days), '2023-03-01');
});
