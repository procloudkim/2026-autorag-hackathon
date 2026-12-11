// Pure helpers for the lookup page; the page code in app.js only draws what these return.

export const LANES = ["지배권", "자금 조달", "보증과 대여", "영업", "주의 사건"];
export const WATCH_LANE = "주의 사건";

export const option = (company) => `${company.name} (${company.stock_code})`;

export function search(companies, query) {
  const wanted = query.trim();
  if (!wanted) return [];
  const exact = companies.filter((company) => option(company) === wanted || company.stock_code === wanted);
  return exact.length ? exact : companies.filter((company) => company.name.includes(wanted)).slice(0, 20);
}

export function counts(events, kinds) {
  const watch = events.filter((event) => kinds[event[1]].lane === WATCH_LANE).length;
  return { behaviour: events.length - watch, watch, followUp: events.filter((event) => event[5]).length };
}

// The terms a reader of this company's history meets, each with its plain explanation.
export function glossary(events, kinds) {
  const met = new Set(events.map((event) => event[1]));
  return Object.entries(kinds).filter(([kind]) => met.has(kind)).map(([, term]) => term);
}

// The period is drawn from the first day of its first year to the last day of its last year.
export function years(period) {
  const first = Number(period[0].slice(0, 4));
  return Array.from({ length: Number(period[1].slice(0, 4)) - first + 1 }, (_, index) => first + index);
}

export function marks(events, kinds, period, lanes = LANES) {
  const span = years(period);
  const start = Date.UTC(span[0], 0, 1);
  const end = Date.UTC(span[span.length - 1], 11, 31);
  return events.map((event) => ({
    event,
    along: (Date.parse(event[0]) - start) / (end - start),
    lane: lanes.indexOf(kinds[event[1]].lane),
    watch: kinds[event[1]].lane === WATCH_LANE,
    followUp: Boolean(event[5]),
  }));
}
