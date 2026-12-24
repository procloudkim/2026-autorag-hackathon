import { asOf, LANES, counts, formerName, formerNames, glossary, isWatch, marks, option, ranking, search, yearEnding, years } from "./history.mjs";

const SVG = "http://www.w3.org/2000/svg";
const MARKETS = { Y: "유가증권시장", K: "코스닥", N: "코넥스", E: "상장폐지" };
const PAGES = "https://procloudkim.github.io/2026-autorag-hackathon/", CASES = ["006740", "215600", "009410"];  // the verified cases exist only there
const LEFT = 124, RIGHT = 16, LANE = 34, TOP = 12, FIRST_ROWS = 30, TOP_RANKS = 10;
const result = document.getElementById("result");
const tip = document.getElementById("tip");
const overview = document.getElementById("overview");
const cutoff = overview ? null : new URLSearchParams(location.search).get("as_of");
let data;

function el(name, attributes = {}, ...children) {
  const node = name === "svg" || attributes.svg ? document.createElementNS(SVG, name) : document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) {
    if (key === "text") node.textContent = value;
    else if (key !== "svg") node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

const original = (receipt) => `https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${receipt}`;
const usedUntil = ([name, day]) => (day ? `이 기업이 ${day}까지 쓴 이름은 ${name}입니다.` : `이 기업이 ${cutoff}에 쓰던 이름은 ${name}입니다.`);
const described = ([day, kind, title, , size, followUp]) => `${day} ${data.kinds[kind].label}${followUp ? " (후속 공시)" : ""}${size ? `, ${size}` : ""}: ${title}`;

function showTip(event) {
  const box = event.currentTarget.getBoundingClientRect();
  tip.textContent = event.currentTarget.dataset.tip;
  tip.hidden = false;
  tip.style.left = `${Math.max(8, Math.min(window.innerWidth - tip.offsetWidth - 8, box.left + box.width / 2 - tip.offsetWidth / 2))}px`;
  tip.style.top = `${window.scrollY + box.top - tip.offsetHeight - 8}px`;
}

function timeline(events) {
  const span = years(data.period);
  const WIDTH = Math.max(300, Math.min(720, result.clientWidth - 42));  // drawn at the panel's width so the labels keep their size on a phone
  const height = TOP + LANE * LANES.length + 24;
  const across = (along) => LEFT + along * (WIDTH - LEFT - RIGHT);
  const svg = el("svg", { viewBox: `0 0 ${WIDTH} ${height}`, role: "group", "aria-label": "공시 이력 타임라인입니다. 같은 내용이 아래 표에 있습니다.", class: "timeline" });
  LANES.forEach((lane, index) => {
    const y = TOP + LANE * index + LANE / 2;
    svg.append(el("line", { svg: true, x1: LEFT, x2: WIDTH - RIGHT, y1: y, y2: y, class: "lane" }),
      el("text", { svg: true, x: LEFT - 12, y: y + 4, "text-anchor": "end", class: "lane-name", text: lane }));
  });
  const yearWidth = (WIDTH - LEFT - RIGHT) / span.length;
  const labelEvery = Math.ceil(42 / yearWidth);
  span.forEach((year, index) => {
    const x = across(index / span.length);
    svg.append(el("line", { svg: true, x1: x, x2: x, y1: TOP, y2: TOP + LANE * LANES.length, class: "year" }));
    if (index === 0 || (index >= labelEvery && (span.length - 1 - index) % labelEvery === 0)) {
      svg.append(el("text", { svg: true, x: x + yearWidth / 2, "text-anchor": "middle", y: height - 6, class: "year-name", text: year }));
    }
  });
  for (const mark of marks(events, data.kinds, data.period)) {
    const x = across(mark.along), y = TOP + LANE * mark.lane + LANE / 2;
    const shape = mark.watch
      ? el("rect", { svg: true, x: x - 5, y: y - 5, width: 10, height: 10, transform: `rotate(45 ${x} ${y})`, class: mark.followUp ? "mark watch follow-up" : "mark watch" })
      : el("circle", { svg: true, cx: x, cy: y, r: 5, class: "mark" });
    const link = el("a", { svg: true, href: original(mark.event[3]), target: "_blank", rel: "noopener", "aria-label": described(mark.event), "data-tip": described(mark.event) }, shape);
    for (const [name, handler] of [["mouseenter", showTip], ["focus", showTip], ["mouseleave", () => { tip.hidden = true; }], ["blur", () => { tip.hidden = true; }]]) link.addEventListener(name, handler);
    svg.append(link);
  }
  return svg;
}

function table(events) {
  const sized = events.some((event) => event[4]);  // a column that is empty for every row only raises a question
  const explained = [["지분율", "지분율은 기업의 전체 주식에서 한 주주가 가진 주식의 비율입니다."], ["자기자본", "자기자본은 기업의 자산에서 빚을 뺀 금액입니다."]]
    .filter(([word]) => events.some((event) => event[4].includes(word))).map(([, meaning]) => ` ${meaning}`).join("");
  const rows = [...events].reverse().map(([day, kind, title, receipt, size, followUp], index) => el("tr", index < FIRST_ROWS ? {} : { hidden: "" },
    el("td", { class: "day", text: day }),
    el("td", {}, el("span", { class: isWatch(data.kinds[kind].lane) ? "kind watch" : "kind", text: data.kinds[kind].label }),
      ...(followUp ? [el("span", { class: "muted", text: " 후속" })] : [])),
    el("td", {}, el("a", { href: original(receipt), target: "_blank", rel: "noopener", text: title }), el("span", { class: "muted", text: " (원문 보기)" })),
    ...(sized ? [el("td", { class: "size", text: size })] : [])));
  const list = el("table", {},
    el("caption", { text: `최근 공시가 위에 있습니다. 제목을 누르면 DART 원문이 열립니다.${sized ? " 금액이나 비율 같은 주요 내용은 각 공시가 처음 나왔을 때의 본문에서 읽었습니다. 나중에 정정된 값과 다를 수 있습니다. 주요 내용이 없는 공시는 본문에서 값을 읽지 못했거나 읽을 항목을 정하지 않은 공시입니다." : ""}${explained}` }),
    el("thead", {}, el("tr", {}, ...["날짜", "종류", "공시 제목", ...(sized ? ["주요 내용"] : [])].map((name) => el("th", { scope: "col", text: name })))),
    el("tbody", {}, ...rows));
  if (rows.length <= FIRST_ROWS) return [list];
  const more = el("button", { type: "button", class: "more", text: `더 오래된 공시 ${rows.length - FIRST_ROWS}건 보기` });
  more.addEventListener("click", () => { rows.forEach((row) => row.removeAttribute("hidden")); more.remove(); });
  return [list, more];
}

function terms(events) {
  const met = glossary(events, data.kinds);
  const roomy = window.matchMedia("(min-width: 641px)").matches;  // on a phone the list would push the filings far down
  return el("details", roomy ? { open: "" } : {}, el("summary", { text: `이 기업의 공시에 나온 용어 ${met.length}개` }),
    el("dl", { class: "guide" }, ...met.flatMap((term) => [el("dt", { text: term.label }), el("dd", { text: term.plain })])));
}

function showCompany(company, remember = true) {
  const { behaviour, told, taken, followUp } = counts(company.events, data.kinds);
  const labels = [["주요 경영 공시", behaviour], ["기업이 알린 문제", told], ["거래소가 내린 조치", taken]];
  const head = [
    el("h2", { text: company.name }),
    el("p", { class: "company-meta", text: `${company.stock_code} / ${MARKETS[company.market] ?? "시장 미상"} / ${data.period[0]} ~ ${data.period[1]}` }),
  ];
  if (company.old?.length) head.push(el("p", {}, ...formerNames(company).flatMap((former) => [usedUntil(former), el("br")])));
  head.push(el("dl", { class: "counts" }, ...labels.map(([label, count]) =>
    el("div", {}, el("dt", { text: label }), el("dd", { text: `${count}건` })))));
  if (followUp) head.push(el("p", { class: "help", text: `위의 건수에는 후속 공시 ${followUp}건을 넣지 않았습니다. 후속 공시는 앞서 알린 일을 다시 알렸거나 죄가 인정되지 않은 결과만 알린 공시입니다. 아래 목록에서는 후속 공시도 볼 수 있습니다.` }));
  const legend = el("p", { class: "legend" }, el("span", { class: "key" }), "주요 경영 공시 ", el("span", { class: "key watch" }), "기업이 알린 문제와 거래소가 내린 조치 ", el("span", { class: "key watch follow-up" }), "후속 공시");
  const body = company.events.length
    ? [legend, timeline(company.events), terms(company.events), ...table(company.events)]
    : [el("p", { text: "이 기간에는 주요 경영 공시도 없고 기업이 알린 문제나 거래소가 내린 조치도 없습니다. 정기보고서 같은 다른 공시는 이 화면에 나오지 않습니다. 공시가 없어도 기업에 문제가 있을 수 있습니다." })];
  result.replaceChildren(...head, ...body);
  document.title = `${company.name} 공시 이력 | RiskGraph`;
  if (cutoff !== null) {
    const banner = document.getElementById("as-of");
    banner.hidden = false;
    banner.replaceChildren(`공시 기준일 ${cutoff}  `, el("a", {href: `?c=${company.stock_code}#result`, text: "전체 기간 보기"}));
    result.prepend(el("p", { class: "muted", text: `${cutoff}까지 나온 공시만 보여 줍니다. 기업 이름과 상장 상태는 자료를 모은 시점 기준입니다.` }),
      ...(CASES.includes(company.stock_code) ? [el("a", { href: `${PAGES}?case=${company.stock_code}&day=${cutoff}#cases`, text: "이 기업의 검증 사례와 원문 보기" })] : []));
  }
  if (remember) history.pushState({}, "", `?c=${company.stock_code}` + (cutoff ? `&as_of=${cutoff}` : ""));
}

function lookUp(query, remember = true) {
  const found = search(data.companies, query);
  if (found.length === 1) return showCompany(found[0], remember);
  if (!found.length) return result.replaceChildren(el("p", { text: "입력한 이름이나 종목코드와 맞는 기업이 없습니다. 지금 쓰는 이름이나 종목코드 여섯 자리로 다시 찾으면 됩니다." }));
  const choices = found.map((company) => {
    const button = el("button", { type: "button", text: option(company) });
    button.addEventListener("click", () => showCompany(company));
    const before = formerName(company, query);
    return el("li", {}, button, ...(before ? [" ", el("span", { class: "muted", text: usedUntil(before) })] : []));
  });
  result.replaceChildren(el("p", { text: `기업 ${found.length}곳을 찾았습니다. 아래에서 하나를 고르면 됩니다.` }), el("ul", { class: "choices" }, ...choices));
}

// The landing board: the companies with the most kinds of trouble and measure in the twelve months the data ends with.
function board() {
  const to = data.period[1];
  const from = [data.period[0], yearEnding(to)].sort().pop();
  const withDelisted = document.getElementById("with-delisted").checked;
  const rows = ranking(data.companies, data.kinds, from, to, withDelisted);
  const among = withDelisted ? "상장폐지된 기업까지 포함하면" : "지금 상장된 기업 가운데";
  const [note, count] = overview ? [`${from} ~ ${to}`, `문제나 조치를 알린 공시가 있었던 기업 ${rows.length.toLocaleString("ko-KR")}곳`]
    : cutoff !== null ? [`${from}부터 ${to}까지 문제와 조치를 알린 공시의 종류가 많은 기업부터 차례로 보여 줍니다. 기업을 누르면 그 기업의 공시 이력이 아래에 열립니다.`,
      `${among} 이 기간에 이런 공시가 한 건 이상 있었던 곳은 ${rows.length}곳입니다. 위 목록은 최대 ${TOP_RANKS}곳까지 보여 줍니다.`]
    : [`아래 ${TOP_RANKS}곳은 ${from}부터 ${to}까지 1년 동안 문제와 조치를 알린 공시의 종류가 가장 많았던 기업입니다. 기업을 누르면 그 기업의 공시 이력이 아래에 열립니다.`,
      `${among} 이 1년 동안 이런 공시가 한 건 이상 있었던 곳은 ${rows.length}곳입니다. 위 목록은 그중 상위 ${TOP_RANKS}곳입니다. 순위는 하루에 한 번 전날 공시까지 넣어 다시 매깁니다.`];
  document.getElementById("ranking-note").textContent = note;
  document.getElementById("ranking-count").textContent = count;
  const items = rows.slice(0, TOP_RANKS).map((row, index) => {
    const target = overview ? { href: `history/?c=${row.company.stock_code}#result` } : { type: "button" };
    const open = el(overview ? "a" : "button", { ...target, class: "rank-item" },
      el("span", { class: "rank", text: `${index + 1}` }),
      el("span", { class: "name", text: row.company.name }),
      el("span", { class: "chips" }, ...row.kinds.flatMap((kind) => [el("span", { class: "kind watch", text: data.kinds[kind].label }), " "])),
      el("span", { class: "figures" }, el("strong", { text: `공시 종류 ${row.kinds.length}개` }), el("span", { text: ` 공시 ${row.count}건` }), el("span", { text: ` 마지막 공시일 ${row.last}` })));
    if (!overview) open.addEventListener("click", () => { showCompany(row.company); result.scrollIntoView({ block: "start" }); result.focus({ preventScroll: true }); });
    return el("li", {}, open);
  });
  document.getElementById("ranking").replaceChildren(...items);
  return rows;
}

function fromAddress(first = null) {
  const code = new URLSearchParams(location.search).get("c");
  lookUp(code || (first ?? board()[0])?.company.stock_code || "215600", false);  // the top of the board, so the page never opens empty
}

async function start() {
  try {
    const answer = await fetch(new URL("./data.json", import.meta.url));
    if (!answer.ok) throw new Error(answer.status);
    data = asOf(await answer.json(), cutoff);
  } catch (error) {
    if (!overview && error instanceof RangeError) {
      document.getElementById("coverage").textContent = "주소에 적힌 공시 기준일이 올바른 날짜가 아니거나 자료 기간을 벗어났습니다.";
      document.getElementById("lookup").hidden = true;
      return result.replaceChildren(el("a",{href:"./",text:"전체 기간으로 다시 열기"}));
    }
    const again = el("button", { type: "button", text: "다시 시도" });
    again.addEventListener("click", start);
    if (overview) {
      document.getElementById("ranking-note").textContent = "공시 자료를 불러오지 못했습니다.";
      return document.getElementById("ranking").replaceChildren(el("li", {}, again));
    }
    document.getElementById("coverage").textContent = "공시 자료를 불러오지 못했습니다.";
    return result.replaceChildren(el("p", { text: "공시 자료를 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도하면 됩니다." }), again);
  }
  document.getElementById("companies").replaceChildren(...data.companies.map((company) => el("option", { value: option(company) })));
  const first = board()[0];
  document.getElementById("with-delisted").disabled = false;
  if (overview) return;
  const withEvents = data.companies.filter((company) => company.events.length).length;
  const month = (day) => `${day.slice(0, 4)}년 ${Number(day.slice(5, 7))}월`;
  const total = data.companies.length.toLocaleString("ko-KR");
  document.getElementById("coverage").textContent = `이 화면에는 상장사 ${total}곳이 ${month(data.period[0])}부터 ${cutoff ?? month(data.period[1])}까지 낸 공시의 제목이 들어 있습니다. 나중에 상장폐지된 기업도 들어 있습니다. 모은 공시는 주요사항보고, 지분공시, 거래소공시 세 갈래입니다. 사업보고서처럼 해마다 또는 분기마다 내는 정기보고서는 없습니다. ${cutoff === null ? "자료는 하루에 한 번 전날 공시까지 넣어 갱신합니다. " : ""}${total}곳 가운데 ${withEvents.toLocaleString("ko-KR")}곳에 아래에서 설명하는 세 가지 공시가 한 건 이상 있습니다.`;
  document.getElementById("all-terms").replaceChildren(...Object.values(data.kinds).flatMap((term) => [el("dt", { text: `${term.label} (${term.lane})` }), el("dd", { text: term.plain })]));
  fromAddress(first);
  if (location.hash === "#result") result.scrollIntoView({ block: "start" });
}

document.getElementById("lookup")?.addEventListener("submit", (event) => {
  event.preventDefault();
  lookUp(document.getElementById("query").value);
  result.focus();
});
if (cutoff !== null) {
  // The example groups and comparison use outcomes from the entire collection.
  for (const section of document.querySelectorAll('#examples, #compare, a[href="#compare"]')) section.remove();
}
for (const button of document.querySelectorAll(".examples button")) button.addEventListener("click", () => lookUp(button.dataset.code));
document.getElementById("with-delisted").disabled = true;
document.getElementById("with-delisted").addEventListener("change", board);
if (!overview) window.addEventListener("popstate", () => fromAddress());
start();
