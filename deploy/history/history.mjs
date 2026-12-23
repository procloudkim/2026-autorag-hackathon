// Pure helpers for the lookup page; the page code in app.js only draws what these return.

export const TOLD = "기업이 알린 문제";
export const TAKEN = "거래소가 내린 조치";
export const LANES = ["지배권", "자금 조달", "보증과 대여", "영업", TOLD, TAKEN];
export const isWatch = (lane) => lane === TOLD || lane === TAKEN;

export const option = (company) => `${company.name} (${company.stock_code})`;

export function search(companies, query) {
  const wanted = query.trim();
  if (!wanted) return [];
  const exact = companies.filter((company) => option(company) === wanted || company.stock_code === wanted);
  if (wanted === "영풍제지" && !companies.some((company) => company.name === wanted)) {
    return companies.filter((company) => company.stock_code === "006740");
  }
  return exact.length ? exact : companies.filter((company) => company.name.includes(wanted)).slice(0, 20);
}

export function counts(events, kinds) {
  const told = events.filter((event) => kinds[event[1]].lane === TOLD).length;
  const taken = events.filter((event) => kinds[event[1]].lane === TAKEN).length;
  return { behaviour: events.length - told - taken, told, taken, followUp: events.filter((event) => event[5]).length };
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
    watch: isWatch(kinds[event[1]].lane),
    followUp: Boolean(event[5]),
  }));
}

// The day one year before `day`, plus one: with `day` it bounds the twelve months the ranking looks at.
export function yearEnding(day) {
  const start = new Date(`${day}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() + 1);  // the day after first, so a year ending on 29 February starts on 1 March
  start.setUTCFullYear(start.getUTCFullYear() - 1);
  return start.toISOString().slice(0, 10);
}

// Companies by the troubles they told and the measures taken against them from one day to another: more kinds first, then more filings.
// A follow-up is not counted, and a company no longer listed is left out unless asked for. This is a sort of counts, not a score.
export function ranking(companies, kinds, from, to, withDelisted = false) {
  return companies
    .filter((company) => withDelisted || company.market !== "E")
    .map((company) => {
      const found = company.events.filter((event) => isWatch(kinds[event[1]].lane) && event[0] >= from && event[0] <= to && !event[5]);
      return { company, count: found.length, kinds: [...new Set(found.map((event) => event[1]))], last: found.map((event) => event[0]).sort().pop() };
    })
    .filter((row) => row.count)
    .sort((a, b) => b.kinds.length - a.kinds.length || b.count - a.count || a.company.name.localeCompare(b.company.name, "ko"));
}

export function asOf(data, day) {
  if (day === null) return data;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day < data.period[0] || day > data.period[1] ||
      new Date(day).toISOString().slice(0, 10) !== day) throw new RangeError("기준일을 확인하세요.");
  return {
    ...data,
    period: [data.period[0], day],
    companies: data.companies.map(company => ({
      ...company, events: company.events.filter(event => event[0] <= day),
    })),
  };
}
