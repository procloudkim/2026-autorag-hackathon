import {spawn} from 'node:child_process';
import {DatabaseSync} from 'node:sqlite';
import {setTimeout as sleep} from 'node:timers/promises';
import {mkdirSync} from 'node:fs';
import {read, write, list, del} from '../vercel/lib/mailbox.mjs';
import {parseAnalysis} from '../vercel/lib/request.mjs';

mkdirSync('.scratch/public-worker', {recursive:true, mode:0o700});
const ledger = new DatabaseSync('.scratch/public-worker/usage.sqlite');
ledger.exec('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, day TEXT NOT NULL)');
const limit = 80;

async function analyze(input) {
  const {BLOB_READ_WRITE_TOKEN: _mailboxToken, ...environment} = process.env;
  const child = spawn('.venv/bin/python',['-B','deploy/wsl/public_result.py'],
    {env:{...environment,PYTHONPATH:'src'},stdio:['pipe','pipe','ignore'],timeout:135000});
  child.stdin.on('error',()=>{});
  child.stdin.end(JSON.stringify(input));
  let output='';
  child.stdout.setEncoding('utf8');
  child.stdout.on('data', chunk => {output+=chunk;});
  const code = await new Promise((resolve,reject)=>{child.once('error',reject);child.once('close',resolve);});
  if (code !== 0) throw Error('analysis unavailable');
  return JSON.parse(output);
}

async function processJob(path) {
  const job=await read(path);
  if (!job) return;
  const resultPath='results/'+job.id+'.json';
  if (await read(resultPath)) {await del(path); return;}
  const day=new Date().toISOString().slice(0,10);
  let result;
  if (Date.now()-job.created>180000) {
    result={status:'error',error:'분석 서버 대기 시간이 지났습니다. 다시 요청하세요.'};
  } else if (ledger.prepare('SELECT COUNT(*) AS n FROM runs WHERE day=?').get(day).n>=limit) {
    result={status:'error',error:'오늘의 공개 분석 한도에 도달했습니다. UTC 자정 이후 다시 이용하세요.'};
  } else if (!ledger.prepare('INSERT OR IGNORE INTO runs VALUES(?,?)').run(job.id,day).changes) {
    result={status:'error',error:'이전 실행이 중단되었습니다. 새 질문으로 다시 시도하세요.'};
  } else {
    try {result=await analyze(parseAnalysis(job.input));}
    catch {result={status:'error',error:'현재 원문 분석에 연결하지 못했습니다. 잠시 후 다시 시도하세요.'};}
  }
  await write(resultPath,result);
  await del(path);
  ledger.prepare('DELETE FROM runs WHERE day < ?').run(day);
  console.log('job',result.status);
}

let signal, sweep=0;
for (;;) {
  let delay=30000;
  try {
    const latest=(await read('signal.json'))?.id;
    if (latest !== signal || Date.now()-sweep>3600000) {
      const pending=await list({prefix:'pending/',limit:100});
      for (const item of pending.blobs) await processJob(item.pathname);
      if (!pending.hasMore) {signal=latest; sweep=Date.now();}
      if (pending.blobs.length) delay=1800;
    }
  } catch(e) {console.error('private mailbox unavailable',e.name);}
  await sleep(delay);
}
