import {randomUUID} from 'node:crypto';
import {read, write} from '../lib/mailbox.mjs';
import {parseAnalysis} from '../lib/request.mjs';

export default async function handler(req, res) {
  res.setHeader('Cache-Control','private, no-store');
  if (req.method !== 'POST') return res.status(405).setHeader('Allow','POST').end();
  if (!req.headers['content-type']?.startsWith('application/json')) return res.status(415).end();
  const body = req.body;
  if (body && Object.hasOwn(body,'id')) {
    if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(body.id)) return res.status(400).end();
    try {
      const result = await read('results/'+body.id+'.json');
      return res.status(result ? 200 : 202).json(result || {status:'pending'});
    } catch {return res.status(503).json({error:'결과 보관소에 연결할 수 없습니다.'});}
  }
  let input;
  try { input = parseAnalysis(body); } catch(e) {return res.status(400).json({error:e.message});}
  const id=randomUUID(), now=Date.now(), slot=Math.floor(now/20000);
  try {
    await write('pending/'+slot+'.json', {id, created:now, input});
  } catch(e) {
    if (/already exists|overwrite|precondition|conflict/i.test(e.message)) {
      return res.status(429).setHeader('Retry-After','20').json({error:'다른 분석을 접수했습니다. 20초 뒤 다시 시도하세요.'});
    }
    return res.status(503).json({error:'분석을 접수할 수 없습니다. 잠시 후 다시 시도하세요.'});
  }
  // The worker also sweeps recent jobs after startup and on a periodic fallback.
  try { await write('signal.json',{id},true); } catch {}
  return res.status(202).json({id, status:'pending'});
}
