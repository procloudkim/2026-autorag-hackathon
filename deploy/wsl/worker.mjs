// Outbound-only worker on the WSL host. It publishes the snapshot state, keeps the public read models warm and
// serves queued reads and asks from the private mailbox through the loopback workspace API. The logic lives in
// worker-core.mjs; this entry wires the real mailbox, loopback fetch, Python runners, ledger and loop timing.
//
// Switches (the systemd unit sets neither):
//   RISKGRAPH_LOOPBACK_URL     another local base URL for the workspace API (local simulator)
//   RISKGRAPH_DEV_MAILBOX_DIR  use the filesystem mailbox of deploy/dev instead of the Blob store
import {spawn} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {setTimeout as sleep} from 'node:timers/promises';
import {mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {IDLE_MS, createLedger, createWorker} from './worker-core.mjs';

const LOOPBACK_URL = 'http://127.0.0.1:18081';
const LOOPBACK_TIMEOUT_MS = 20000;
const PYTHON_TIMEOUT_MS = 135000;
const MAX_OUTPUT_BYTES = 4 * 1024 * 1024;

function loopbackBase(configured) {
  const base = new URL(configured || LOOPBACK_URL);
  const local = base.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(base.hostname);
  if (!local || base.username || base.pathname !== '/' || base.search) throw new Error('RISKGRAPH_LOOPBACK_URL must be a local http origin');
  return base.origin;
}

const base = loopbackBase(process.env.RISKGRAPH_LOOPBACK_URL);
const simulatedMailbox = process.env.RISKGRAPH_DEV_MAILBOX_DIR;
let mailbox, database;
if (simulatedMailbox) {
  // Simulator mode never reaches a real store and never shares the production usage ledger.
  delete process.env.BLOB_READ_WRITE_TOKEN;
  mailbox = (await import('../dev/fs-mailbox.mjs')).createFsMailbox(simulatedMailbox);
  database = new DatabaseSync(':memory:');
} else {
  mailbox = await import('../vercel/lib/mailbox.mjs');
  mkdirSync('.scratch/public-worker', {recursive: true, mode: 0o700});
  database = new DatabaseSync('.scratch/public-worker/usage.sqlite');
}

function loopback(path) {
  return fetch(base + path, {headers: {Accept: 'application/json'}, redirect: 'error', signal: AbortSignal.timeout(LOOPBACK_TIMEOUT_MS)});
}

/** Pipe one job input to a projection script and parse the JSON it prints. The mailbox token is not passed on. */
async function runPython(script, input) {
  const {BLOB_READ_WRITE_TOKEN: _mailboxToken, ...environment} = process.env;
  const child = spawn('.venv/bin/python', ['-B', join(import.meta.dirname, script)],
    {env: {...environment, PYTHONPATH: 'src'}, stdio: ['pipe', 'pipe', 'ignore'], timeout: PYTHON_TIMEOUT_MS});
  child.stdin.on('error', () => {});
  child.stdin.end(JSON.stringify(input));
  let output = '';
  child.stdout.setEncoding('utf8');
  child.stdout.on('data', chunk => {
    output += chunk;
    if (output.length > MAX_OUTPUT_BYTES) child.kill();
  });
  const code = await new Promise((resolve, reject) => { child.once('error', reject); child.once('close', resolve); });
  if (code !== 0) throw Error('analysis unavailable');
  return JSON.parse(output);
}

const worker = createWorker({
  mailbox, loopback,
  runAsk: input => runPython('public_ask.py', input),
  runLegacy: input => runPython('public_result.py', input),
  ledger: createLedger(database),
  now: Date.now,
  log: (...parts) => console.log(parts.join(' ')),
});

for (;;) {
  let delay = IDLE_MS;
  try {
    delay = await worker.tick();
  } catch (e) {
    console.error('private mailbox unavailable', e.name);
  }
  await sleep(delay);
}
