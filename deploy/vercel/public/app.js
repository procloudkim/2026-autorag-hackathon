import {examples} from './cases.js';

const el = id => document.getElementById(id);
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const stageLabels = {
  verified: '원문 대조 완료', ok: '완료', ready: '준비됨', not_run: '실행 전',
  no_evidence: '적격 근거 없음', no_path: '관계 경로 없음', unavailable: '연결할 수 없음',
  not_ready: '준비되지 않음', unverified_output: '응답에서 인용을 검증하지 못함',
  unverified_missing_key: '인증 설정이 없어 미검증', abstained: '판단 유보',
  no_eligible_excerpts: '선택할 원문 구간 없음', not_run_no_verified_selection: '검증된 인용이 없어 실행 생략',
  inconsistent_lineage: '원문과 관계 기록 불일치',
};
const stageLabel = status => stageLabels[status] || '결과 미확인';
const relationLabels = {
  ANNOUNCED_BOND_ISSUANCE: '사채 발행 결정', REPORTED_BOND_SETTLEMENT: '사채 발행 결과',
  YIELD_CONDITIONED_ON: '수익률 변경 조건', POSITIVE_RESULT_PRESERVES_YIELD: '기존 수익률 유지 조건',
  PROVIDES_GUARANTEE: '보증 제공', MAY_TRANSFER_REPAYMENT_BURDEN: '조건부 상환 부담',
  HAS_LIQUIDITY_MITIGATION: '유동성 완화 근거', HAS_MAJOR_SHAREHOLDER: '최대주주',
  PLEDGES_SHARES: '주식담보 설정', ANNOUNCED_DEBT_GUARANTEE: '채무보증 결정',
  NAMED_GUARANTEE_CREDITOR: '공시에 기재된 채권자', ANNOUNCED_LOAN_DECISION: '금전 대여 결정',
  NAMES_LOAN_BORROWER: '공시에 기재된 차입자', DISCLOSES_NO_CONTROL_CHANGE_FOR_THIS_LOAN: '이 대여에 따른 경영권 변동 없음',
  FILED_DISCLOSURE: '공시 제출', HAS_SOURCE_SECTION: '원문 수록 구간',
};

function text(tag, value, parent) {
  const node = document.createElement(tag);
  node.textContent = value;
  parent.append(node);
  return node;
}

function setExample() {
  [el('date').value, el('question').value] = examples[el('company').value];
}
for (const name of Object.keys(examples)) text('option', name, el('company'));
el('company').addEventListener('change', setExample);
setExample();

function link(src, parent, label) {
  let url;
  try { url = new URL(src.source_url); } catch { return; }
  if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return;
  const a = text('a', label || src.title + ' 원문 열기', parent);
  a.href = url.href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  text('span', ' (새 탭)', a).className = 'sr-only';
}

function details(title, parent) {
  const node = text('details', '', parent);
  text('summary', title, node);
  return node;
}

function draw(data, input) {
  const target = el('results');
  target.replaceChildren();
  const heading = text('h2', input.company + ' 분석 결과', target);
  heading.tabIndex = -1;
  const {receipt, cards} = data;
  const cov = receipt.coverage;
  text('small', '분석 기준일 ' + input.cutoff + ' 당일 포함', target);
  text('p', input.question, target);

  const allSources = cards.flatMap(card => [...card.citations, ...card.mitigations]);
  const excerpt = cov.qwen.verified_excerpt;
  if (cov.qwen.status === 'verified' && excerpt?.quote) {
    const answer = text('article', '', target);
    text('h3', 'Qwen이 선택한 원문 인용', answer);
    text('blockquote', excerpt.quote, answer);
    const src = [...allSources, ...(cov.openai.verified_evidence || [])]
      .find(item => item.evidence_id === excerpt.evidence_id && item.source_url);
    if (src) link(src, answer, '인용한 원문 열기');
  }
  if (!cards.length) {
    const message = cov.evidence?.status === 'no_evidence'
      ? '이 기업에서 기준일까지 공개된 근거를 찾지 못했습니다. 날짜를 바꿔 다시 확인해 보세요.'
      : '이번 질문에서 원문으로 확인할 수 있는 관계가 없어 판단을 유보했습니다. 아래 실행 기록에서 어느 단계까지 진행됐는지 확인하세요.';
    text('p', message, target);
  }

  for (const card of cards) {
    const article = text('article', '', target);
    text('div', card.path_kind === 'risk' ? '계약의 위험 조건' : '공시에서 원문까지', article).className = 'kind';
    text('h3', card.title, article);
    if (card.risk_trigger) text('p', '발생 조건　' + card.risk_trigger, article);
    if (card.potential_impact) text('p', '가능한 영향　' + card.potential_impact, article);
    if (card.uncertainty) text('p', card.uncertainty, article);
    const graph = details(card.path_kind === 'risk' ? '기업과 계약의 연결 보기' : '공시와 원문의 연결 보기', article);
    for (const edge of card.edges || []) {
      const source = card.citations.find(item => item.evidence_id === edge.evidence_id);
      const step = text('p', edge.from + ' → ' + edge.to, graph);
      const kind = edge.kind?.replace(/^RG_ETL_/, '');
      if (kind) text('small', relationLabels[kind] || kind, step);
      if (source) link(source, step);
    }
    for (const [group, items] of [['공시 근거', card.citations], ['반증 또는 완화 근거', card.mitigations]]) {
      for (const source of items) {
        const item = details(group + '　' + source.published_at + '　' + source.title, article);
        text('p', source.location, item);
        text('blockquote', source.quote, item);
        link(source, item);
      }
    }
  }

  const sources = new Map(allSources.map(s => [s.source_url, s]));
  if (sources.size) {
    const timeline = details('공개일 순서로 원문 보기', target);
    for (const source of [...sources.values()].sort((a, b) => a.published_at.localeCompare(b.published_at))) {
      const entry = text('p', source.published_at + '　', timeline);
      link(source, entry);
    }
  }
  for (const warning of data.warnings) text('p', warning, target);

  const extra = details('검색과 모델 실행 기록', target);
  extra.className = 'meta';
  text('p', '실행 번호　' + receipt.execution.id, extra);
  if (Number.isInteger(cov.etl.document_count)) text('p', '전체 자료　' + cov.etl.document_count + '건', extra);
  if (Number.isInteger(cov.evidence?.candidate_document_count)) {
    text('p', '이 기업과 기준일에 맞는 후보 문서　' + cov.evidence.candidate_document_count + '건', extra);
  }
  const methods = (cov.autorag.methods || []).join(', ');
  text('p', 'AutoRAG 공시 검색　' + stageLabel(cov.autorag.status) + (methods ? ' (' + methods + ')' : ''), extra);
  for (const [name, stage] of [['OpenAI 원문 구간 선택', cov.openai], ['Qwen 근거 인용', cov.qwen]]) {
    const model = stage.call?.response_model || stage.call?.requested_model;
    text('p', name + '　' + stageLabel(stage.status) + (model ? ' (' + model + ')' : ''), extra);
  }
  const save = text('button', '실행 기록 저장 (JSON)', extra);
  save.type = 'button';
  save.onclick = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(receipt, null, 2)], {type: 'application/json'}));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'riskgraph-' + receipt.execution.id + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  };
  const follow = text('form', '', target);
  const label = text('label', '같은 기업과 기준일로 이어서 질문하기', follow);
  const q = text('textarea', '', label);
  q.required = true;
  q.maxLength = 1800;
  q.rows = 2;
  text('button', '후속 질문 분석', follow);
  follow.onsubmit = event => {
    event.preventDefault();
    run({...input, question: '이전 질문: ' + input.question + '\n후속 질문: ' + q.value.trim()});
  };
  heading.focus({preventScroll: true});
  heading.scrollIntoView({block: 'start'});
}

async function send(body) {
  const response = await fetch('/api/analysis', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(25000),
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || '요청을 처리할 수 없습니다. 잠시 후 다시 시도하세요.');
  return data;
}

let running = false;
async function run(input) {
  if (running) return;
  const status = el('status');
  const elapsed = el('elapsed');
  if (!input.question.trim() || input.question.length > 2000) {
    status.textContent = input.question.trim()
      ? '이전 질문과 후속 질문을 합해 2,000자 이내로 입력하세요.'
      : '공시에서 확인할 질문을 입력하세요.';
    return;
  }
  running = true;
  for (const field of el('form').elements) field.disabled = true;
  el('results').replaceChildren();
  el('results').setAttribute('aria-busy', 'true');
  status.textContent = '분석 요청을 보내고 있습니다.';
  elapsed.textContent = '';
  status.scrollIntoView({block: 'nearest'});
  try {
    const {id} = await send(input);
    const start = Date.now();
    status.textContent = '요청을 접수했습니다. 이 화면을 열어 두면 분석 서버가 응답할 때 결과가 표시됩니다.';
    while (Date.now() - start < 210000) {
      await pause(4500);
      const data = await send({id});
      if (data.status === 'error') {
        if (data.error === '오늘의 공개 분석 한도에 도달했습니다. UTC 자정 이후 다시 이용하세요.') {
          const reset = new Date();
          reset.setUTCHours(24, 0, 0, 0);
          const day = new Intl.DateTimeFormat('ko-KR', {
            timeZone: 'Asia/Seoul', month: 'long', day: 'numeric',
          }).format(reset);
          throw Error('공개 분석의 하루 한도에 도달했습니다. ' + day + ' 오전 9시(한국 시간)에 다시 이용하세요.');
        }
        throw Error(data.error || '분석 서버에서 결과를 받지 못했습니다. 잠시 후 다시 시도하세요.');
      }
      if (data.status === 'complete') {
        status.textContent = data.cards.length ? '분석이 끝났습니다.' : '분석이 끝났습니다. 확인된 근거 카드는 0개입니다.';
        draw(data, input);
        return;
      }
      elapsed.textContent = '대기 ' + Math.floor((Date.now() - start) / 1000) + '초';
    }
    throw Error('분석 서버의 응답을 기다리는 시간이 지났습니다. 잠시 후 다시 요청하거나 위의 데모 영상을 확인하세요.');
  } catch (error) {
    if (error.name === 'TimeoutError') {
      status.textContent = '서버 연결 시간이 초과됐습니다. 잠시 후 다시 시도하세요.';
    } else if (error instanceof TypeError || error instanceof SyntaxError) {
      status.textContent = '분석 서버에 연결할 수 없습니다. 인터넷 연결을 확인하고 다시 시도하세요.';
    } else {
      status.textContent = error.message || '분석을 마치지 못했습니다. 잠시 후 다시 요청하세요.';
    }
  } finally {
    elapsed.textContent = '';
    el('results').setAttribute('aria-busy', 'false');
    running = false;
    for (const field of el('form').elements) field.disabled = false;
  }
}
el('form').onsubmit = event => {
  event.preventDefault();
  run({company: el('company').value, cutoff: el('date').value, question: el('question').value.trim()});
};
