import {examples} from '../public/cases.js';
export function parseAnalysis(body) {
  if (!body || typeof body !== 'object' || Object.keys(body).sort().join() !== 'company,cutoff,question') throw Error('입력 항목을 확인하세요.');
  const {company, cutoff, question} = body;
  if (typeof company !== 'string' || !Object.hasOwn(examples,company)) throw Error('목록에서 기업을 선택하세요.');
  if (typeof cutoff !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(cutoff) || cutoff.startsWith('0000') || Number.isNaN(Date.parse(cutoff)) ||
      new Date(cutoff).toISOString().slice(0,10) !== cutoff) throw Error('유효한 기준일을 입력하세요.');
  if (typeof question !== 'string' || !question.trim() || question.length > 2000) throw Error('질문은 1~2,000자로 입력하세요.');
  return {company, cutoff, question:question.trim()};
}
