// LOCAL SIMULATOR ONLY. A directory that behaves like the private Blob mailbox (deploy/vercel/lib/mailbox.mjs):
// read, write (with the no-overwrite conflict), list and del. Never deployed and never imported by deploy/vercel.
// Expiry (ttlDays) is accepted and ignored: remove the directory when you are done.
import {randomUUID} from 'node:crypto';
import {link, mkdir, readFile, readdir, rename, stat, unlink, writeFile} from 'node:fs/promises';
import {dirname, join, resolve, sep} from 'node:path';

const SEGMENT = /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/;
const PREFIX = /^[A-Za-z0-9._/-]*$/;
const INCOMING = '.incoming';

function invalid() {
  return new Error('invalid mailbox path');
}

export function createFsMailbox(directory) {
  if (typeof directory !== 'string' || !directory) throw new Error('mailbox directory is required');
  const root = resolve(directory);

  function locate(path) {
    if (typeof path !== 'string' || !path.split('/').every(segment => SEGMENT.test(segment))) throw invalid();
    const file = resolve(root, ...path.split('/'));
    if (!file.startsWith(root + sep)) throw invalid();
    return file;
  }

  async function read(path) {
    const file = locate(path);
    try {
      return JSON.parse(await readFile(file, 'utf8'));
    } catch (error) {
      if (error.code === 'ENOENT') return null;
      throw error;
    }
  }

  /** Same signature as the Blob mailbox. Without `replace` an existing object is a conflict, as on Blob. */
  async function write(path, object, replace = false, _ttlDays = 1) {
    const file = locate(path);
    const incoming = join(root, INCOMING);
    await mkdir(incoming, {recursive: true, mode: 0o700});
    await mkdir(dirname(file), {recursive: true, mode: 0o700});
    const draft = join(incoming, randomUUID());
    await writeFile(draft, JSON.stringify(object), {encoding: 'utf8', mode: 0o600, flag: 'wx'});
    try {
      if (replace) {
        await rename(draft, file);
        return {pathname: path};
      }
      try {
        await link(draft, file);
      } catch (error) {
        if (error.code === 'EEXIST') throw new Error('fs-mailbox: this blob already exists (conflict), pass replace to overwrite');
        throw error;
      }
    } finally {
      await unlink(draft).catch(() => {});
    }
    return {pathname: path};
  }

  async function walk(folder, base, found) {
    let entries;
    try {
      entries = await readdir(folder, {withFileTypes: true});
    } catch (error) {
      if (error.code === 'ENOENT') return;
      throw error;
    }
    for (const entry of entries) {
      if (entry.name.startsWith('.')) continue;
      const pathname = base ? `${base}/${entry.name}` : entry.name;
      if (entry.isDirectory()) await walk(join(folder, entry.name), pathname, found);
      else if (entry.isFile()) found.push(pathname);
    }
  }

  async function list({prefix = '', limit = 1000} = {}) {
    if (typeof prefix !== 'string' || !PREFIX.test(prefix) || prefix.split('/').includes('..')) throw invalid();
    const found = [];
    await walk(root, '', found);
    const matching = found.filter(pathname => pathname.startsWith(prefix)).sort();
    const blobs = [];
    for (const pathname of matching.slice(0, limit)) {
      try {
        const info = await stat(locate(pathname));
        blobs.push({pathname, size: info.size, uploadedAt: info.mtime});
      } catch (error) {
        if (error.code !== 'ENOENT') throw error;
      }
    }
    return {blobs, hasMore: matching.length > limit};
  }

  async function del(paths) {
    for (const path of Array.isArray(paths) ? paths : [paths]) {
      try {
        await unlink(locate(path));
      } catch (error) {
        if (error.code !== 'ENOENT') throw error;
      }
    }
  }

  return {read, write, list, del};
}

// Module-level functions with the same names as deploy/vercel/lib/mailbox.mjs. The simulator redirects that module
// here, so the untouched route files run against the directory named by RISKGRAPH_DEV_MAILBOX_DIR.
let shared = null;
function sharedMailbox() {
  shared ??= createFsMailbox(process.env.RISKGRAPH_DEV_MAILBOX_DIR);
  return shared;
}
export const read = path => sharedMailbox().read(path);
export const write = (path, object, replace, ttlDays) => sharedMailbox().write(path, object, replace, ttlDays);
export const list = options => sharedMailbox().list(options);
export const del = paths => sharedMailbox().del(paths);
