// One fresh MinSync workspace per eligible pool. No production config or model API.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { once } from "node:events";
import { mkdtempDisposableSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { json } from "node:stream/consumers";
import { pathToFileURL } from "node:url";

const [, , packageDir, binary] = process.argv;
const { name, version } = JSON.parse(readFileSync(join(packageDir, "package.json"), "utf8"));
const engine = name + "@" + version;
if (engine !== "@autorag/librarian@2.17.2") throw Error("unexpected librarian version");
const { MinSyncClient } = await import(pathToFileURL(resolve(packageDir, "dist/index.js")));
const binaryPath = resolve(binary);
const minsync = execFileSync(binaryPath, ["--version"], { encoding: "utf8" }).trim().split(" ")[1];
if (minsync !== "0.7.10") throw Error("unexpected MinSync version");

const { question, texts, vectors, query_vector, probe } = await json(process.stdin);
using workspace = mkdtempDisposableSync(join(tmpdir(), "riskgraph-index-"));
const inputs = new Map([["d:hello", probe], ["q:" + question, query_vector]]);
const ids = Object.keys(texts);
if (!ids.length || ids.length > 60 || ids.length !== vectors.length) throw Error("invalid pool");
for (const [i, id] of ids.entries()) {
  if (!/^p[0-9]{3}$/.test(id)) throw Error("invalid passage ID");
  writeFileSync(join(workspace.path, id + ".txt"), texts[id], { flag: "wx", mode: 0o600 });
  // MinSync prepends a filename. Match its entire request to the original Qwen input.
  inputs.set("d:" + id + ".txt\n" + texts[id], vectors[i]);
}

// Serve only the already computed vectors via the TEI loopback protocol.
const server = createServer(async (req, res) => {
  try {
    if (req.method !== "POST" || req.url !== "/embed") throw Error();
    let body = "";
    req.setEncoding("utf8");
    for await (const part of req) {
      body += part;
      if (body.length > 1024 * 1024) throw Error();
    }
    const batch = JSON.parse(body).inputs;
    if (!batch.length || batch.some(text => !inputs.has(text))) throw Error();
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify(batch.map(text => inputs.get(text))));
  } catch {
    res.writeHead(400).end();
  }
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
try {
  const client = new MinSyncClient({
    binaryPath, workspacePath: workspace.path,
    embedder: { id: "tei:Qwen3-Embedding-0.6B", dimension: 1024, maxRetries: 0,
      baseUrl: "http://127.0.0.1:" + server.address().port, queryPrefix: "q:", passagePrefix: "d:" },
    sparse: { id: "none" }, bm25: { enabled: true, language: "multilingual" },
  });
  const sync = await client.sync();
  if (!sync.ok || sync.filesFailed?.length || sync.synced !== ids.length) throw Error("index mismatch");
  const hits = await client.queryWithRetrievers(question, ids.length,
    { vector: true, bm25: true, sparse: false });
  const manifest = createHash("sha256");
  for (const id of ids) {
    const matches = hits.filter(hit => hit.path === id + ".txt");
    if (matches.length !== 1 || matches[0].text !== id + ".txt\n" + texts[id]) {
      throw Error("indexed text mismatch");
    }
    const hash = createHash("sha256").update(texts[id]).digest("hex");
    manifest.update(id + " " + hash + "\n");
  }
  console.log(JSON.stringify({ engine, minsync, digest: manifest.digest("hex"),
    hits: hits.map(({ path, score, vectorRank, vectorScore, bm25Rank, bm25Score }) =>
      ({ id: path.slice(0, -4), score, vectorRank, vectorScore, bm25Rank, bm25Score })) }));
} finally {
  server.close();
}
