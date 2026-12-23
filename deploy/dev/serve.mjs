// LOCAL SIMULATOR ONLY. This file is never deployed and nothing under deploy/vercel imports it.
//
// It reproduces the public path on this machine without Vercel and without a Blob store:
//   - static files from --static, with exactly the response headers of deploy/vercel/vercel.json;
//   - the untouched function files deploy/vercel/api/v1/*.js and deploy/vercel/api/analysis.js, whose mailbox
//     module is redirected to the filesystem mailbox in --mailbox (deploy/dev/fs-mailbox.mjs).
// Start the worker next to it with RISKGRAPH_DEV_MAILBOX_DIR=<same dir> and RISKGRAPH_LOOPBACK_URL=<local API>.
//
//   node deploy/dev/serve.mjs --static <dir> --mailbox <dir> --port <n>
//
// Dependency-free (node:http). It listens on the loopback interface only.
import {createServer} from 'node:http';
import {registerHooks} from 'node:module';
import {mkdirSync, readFileSync, realpathSync} from 'node:fs';
import {readFile, realpath, stat} from 'node:fs/promises';
import {extname, join, resolve, sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {parseArgs} from 'node:util';

const HOST = '127.0.0.1';
const MAX_BODY_BYTES = 16 * 1024;
const V1_ROUTES = ['companies', 'workspace', 'screener', 'cases', 'ask', 'result'];
const CONTENT_TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.ico': 'image/x-icon', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
  '.map': 'application/json; charset=utf-8', '.webmanifest': 'application/manifest+json',
};

function usage(problem) {
  console.error(`${problem}\nusage: node deploy/dev/serve.mjs --static <dir> --mailbox <dir> --port <n>`);
  process.exit(2);
}

let options;
try {
  options = parseArgs({options: {static: {type: 'string'}, mailbox: {type: 'string'}, port: {type: 'string'}}}).values;
} catch (error) {
  usage(error.message);
}
const port = Number(options.port);
if (!options.static || !options.mailbox || !Number.isInteger(port) || port < 1024 || port > 65535) usage('missing or invalid option');

const vercelRoot = join(import.meta.dirname, '..', 'vercel');
let staticRoot;
try {
  staticRoot = realpathSync(resolve(options.static));
} catch {
  usage('the static directory does not exist');
}
mkdirSync(resolve(options.mailbox), {recursive: true, mode: 0o700});

// The simulator must not be able to reach a real store, whatever the shell environment holds.
delete process.env.BLOB_READ_WRITE_TOKEN;
process.env.RISKGRAPH_DEV_MAILBOX_DIR = resolve(options.mailbox);

// Redirect the Blob mailbox module to the filesystem mailbox before any function file is loaded.
const blobMailbox = pathToFileURL(join(vercelRoot, 'lib', 'mailbox.mjs')).href;
const fileMailbox = pathToFileURL(join(import.meta.dirname, 'fs-mailbox.mjs')).href;
let redirected = 0;
registerHooks({
  resolve(specifier, context, nextResolve) {
    const resolved = nextResolve(specifier, context);
    if (resolved.url !== blobMailbox) return resolved;
    redirected += 1;
    return {...resolved, url: fileMailbox};
  },
});

const functions = new Map();
for (const name of V1_ROUTES) {
  functions.set(`/api/v1/${name}`, (await import(pathToFileURL(join(vercelRoot, 'api', 'v1', `${name}.js`)).href)).default);
}
functions.set('/api/analysis', (await import(pathToFileURL(join(vercelRoot, 'api', 'analysis.js')).href)).default);
if (redirected < functions.size || [...functions.values()].some(handler => typeof handler !== 'function')) {
  console.error('the function files were not bound to the filesystem mailbox; refusing to start');
  process.exit(1);
}

// Header rules of the deployment. Every `source` in vercel.json is a path pattern that is also a valid regular
// expression (currently only "/(.*)"); anything else stops the simulator instead of serving different headers.
const headerRules = (JSON.parse(readFileSync(join(vercelRoot, 'vercel.json'), 'utf8')).headers ?? []).map(rule => {
  if (!/^\/[A-Za-z0-9/_.()*-]*$/.test(rule.source)) throw new Error('unsupported header source in vercel.json');
  return {pattern: new RegExp(`^${rule.source}$`), headers: rule.headers};
});

function finish(res, status, text = '') {
  res.statusCode = status;
  res.setHeader('Content-Type', 'text/plain; charset=utf-8');
  res.end(text);
}

function readBody(req) {
  return new Promise((resolveBody, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', chunk => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(Object.assign(new Error('too large'), {status: 413}));
        req.resume();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => resolveBody(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

/** Mimic the request helpers Vercel adds for Node functions: query, parsed body, status() and json(). */
async function runFunction(handler, req, res, url) {
  const query = {};
  for (const name of new Set(url.searchParams.keys())) {
    const values = url.searchParams.getAll(name);
    query[name] = values.length === 1 ? values[0] : values;
  }
  let body;
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    let raw;
    try {
      raw = await readBody(req);
    } catch (error) {
      return finish(res, error.status ?? 400);
    }
    const type = String(req.headers['content-type'] ?? '').toLowerCase();
    if (type.startsWith('application/json')) {
      try {
        body = raw.length ? JSON.parse(raw.toString('utf8')) : undefined;
      } catch {
        return finish(res, 400, 'Invalid JSON');
      }
    } else if (type.startsWith('application/x-www-form-urlencoded')) {
      body = Object.fromEntries(new URLSearchParams(raw.toString('utf8')));
    } else if (raw.length) {
      body = raw.toString('utf8');
    }
  }
  req.query = query;
  req.body = body;
  res.status = code => { res.statusCode = code; return res; };
  res.json = value => {
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.end(JSON.stringify(value));
    return res;
  };
  await handler(req, res);
}

async function serveStatic(req, res, pathname) {
  if (req.method !== 'GET' && req.method !== 'HEAD') return finish(res, 405);
  let decoded;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return finish(res, 400);
  }
  if (decoded.includes('\0') || decoded.split('/').some(segment => segment.startsWith('.'))) return finish(res, 404, 'Not Found');
  let file = resolve(staticRoot, '.' + decoded);
  try {
    if ((await stat(file)).isDirectory()) file = join(file, 'index.html');
    file = await realpath(file);
    if (file !== staticRoot && !file.startsWith(staticRoot + sep)) return finish(res, 404, 'Not Found');
    const content = await readFile(file);
    res.statusCode = 200;
    res.setHeader('Content-Type', CONTENT_TYPES[extname(file).toLowerCase()] ?? 'application/octet-stream');
    res.setHeader('Content-Length', content.length);
    res.end(req.method === 'HEAD' ? undefined : content);
  } catch {
    finish(res, 404, 'Not Found');
  }
}

const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url, 'http://simulator.invalid');
    for (const rule of headerRules) {
      if (rule.pattern.test(url.pathname)) for (const header of rule.headers) res.setHeader(header.key, header.value);
    }
    const handler = functions.get(url.pathname);
    if (handler) await runFunction(handler, req, res, url);
    else await serveStatic(req, res, url.pathname);
  } catch {
    if (res.headersSent) res.destroy();
    else finish(res, 500);
  }
});

server.listen(port, HOST, () => {
  console.log(`RiskGraph local simulator (not a deployment): http://${HOST}:${port}`);
});
for (const name of ['SIGINT', 'SIGTERM']) {
  process.on(name, () => {
    server.close(() => process.exit(0));
    server.closeAllConnections();
  });
}
