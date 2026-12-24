// Pure helpers for the lookup page; the page code in app.js only draws what these return.

export const TOLD = "기업이 알린 문제";
export const TAKEN = "거래소가 내린 조치";
export const LANES = ["지배권", "자금 조달", "보증과 대여", "영업", TOLD, TAKEN];
export const isWatch = (lane) => lane === TOLD || lane === TAKEN;

export const option = (company) => `${company.name} (${company.stock_code})`;

const formers = (company) => company.old ?? [];  // [name, last day], the latest first; a company that kept its name has no such field

const key = (name) => name.replace(/\s/g, "").replace(/\(주\)|㈜|주식회사/g, "").toUpperCase();  // 포스코 ICT is also typed 포스코ict, or copied as (주)포스코 ICT

// How a query finds a company: 0 the name it has now, 1 a former name, 2 a part of its name, 3 a part of a former name, -1 not at all.
function closeness(company, query) {
  const wanted = key(query), present = key(company.name), old = formers(company).map(([name]) => key(name));
  return [present === wanted, old.includes(wanted), present.includes(wanted), old.some((name) => name.includes(wanted))].indexOf(true);
}

export function search(companies, query) {
  const wanted = query.trim();
  if (!key(wanted)) return [];
  const exact = companies.filter((company) => option(company) === wanted || company.stock_code === wanted);
  if (exact.length) return exact;
  const found = companies.map((company) => [closeness(company, wanted), company]).filter(([rank]) => rank >= 0).sort(([a], [b]) => a - b);
  const present = found[0]?.[0] === 0;  // a whole name in use now brings only the names in use now that contain it as typed
  return found.filter(([rank, company]) => !present || rank < 2 || company.name.includes(wanted)).slice(0, 20).map(([, company]) => company);
}

// The former name and its last day when a query finds a company by it and not by the name it has now.
export function formerName(company, query) {
  if (![1, 3].includes(closeness(company, query))) return undefined;
  return formers(company).find(([name]) => key(name) === key(query)) ?? formers(company).find(([name]) => key(name).includes(key(query)));
}

// A company's former names, one entry for each last day: names given up on one day are two spellings of one name.
export function formerNames(company) {
  return [...new Set(formers(company).map(([, day]) => day))].map((day) => {
    const [name, ...spellings] = formers(company).filter((former) => former[1] === day).map((former) => former[0]);
    return [spellings.length ? `${name}(${spellings.join(", ")})` : name, day];
  });
}

// Follow-ups are left out here as they are in the ranking: some only tell that nobody was found guilty.
export function counts(events, kinds) {
  const first = events.filter((event) => !event[5]);
  const told = first.filter((event) => kinds[event[1]].lane === TOLD).length;
  const taken = first.filter((event) => kinds[event[1]].lane === TAKEN).length;
  return { behaviour: first.length - told - taken, told, taken, followUp: events.length - first.length };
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

// The former names as they stood on `day`: a name taken up later is left out, and the one in use that day has no last day yet.
function formersOn(company, day) {
  const inUse = formers(company).filter(([, last]) => last >= day).at(-1)?.[1];
  return formers(company).flatMap(([name, last]) => (last < day ? [[name, last]] : last === inUse ? [[name, null]] : []));
}

export function asOf(data, day) {
  if (day === null) return data;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day < data.period[0] || day > data.period[1] ||
      new Date(day).toISOString().slice(0, 10) !== day) throw new RangeError("기준일을 확인하세요.");
  return {
    ...data,
    period: [data.period[0], day],
    companies: data.companies.map(company => ({
      ...company, old: formersOn(company, day), events: company.events.filter(event => event[0] <= day),
    })),
  };
}
