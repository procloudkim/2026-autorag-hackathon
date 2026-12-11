import { LANES, counts, glossary, isWatch, marks, option, ranking, search, years } from "./history.mjs";

const SVG = "http://www.w3.org/2000/svg";
const MARKETS = { Y: "지금 유가증권시장에 상장되어 있습니다", K: "지금 코스닥에 상장되어 있습니다", N: "지금 코넥스에 상장되어 있습니다", E: "지금은 상장되어 있지 않습니다" };
const LEFT = 112, RIGHT = 16, LANE = 34, TOP = 12, FIRST_ROWS = 30, TOP_RANKS = 10;
const result = document.getElementById("result");
const tip = document.getElementById("tip");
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
  span.forEach((year, index) => {
    const x = across(index / span.length);
    svg.append(el("line", { svg: true, x1: x, x2: x, y1: TOP, y2: TOP + LANE * LANES.length, class: "year" }),
      el("text", { svg: true, x: x + 4, y: height - 6, class: "year-name", text: `${year}` }));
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
  const rows = [...events].reverse().map(([day, kind, title, receipt, size, followUp], index) => el("tr", index < FIRST_ROWS ? {} : { hidden: "" },
    el("td", { class: "day", text: day }),
    el("td", {}, el("span", { class: isWatch(data.kinds[kind].lane) ? "kind watch" : "kind", text: data.kinds[kind].label }),
      ...(followUp ? [el("span", { class: "muted", text: " 후속" })] : [])),
    el("td", {}, el("a", { href: original(receipt), target: "_blank", rel: "noopener", text: title }), el("span", { class: "muted", text: " (원문 보기)" })),
    ...(sized ? [el("td", { class: "size", text: size })] : [])));
  const list = el("table", {},
    el("caption", { text: `최근 공시가 위에 있습니다. 제목을 누르면 DART 원문이 열립니다.${sized ? " 규모는 공시 본문에 적힌 금액이나 비율입니다. 이 화면을 만들 때 본문까지 읽은 일부 공시에만 표시합니다." : ""}` }),
    el("thead", {}, el("tr", {}, ...["날짜", "종류", "공시 제목", ...(sized ? ["공시에 적힌 규모"] : [])].map((name) => el("th", { scope: "col", text: name })))),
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
  const span = `${data.period[0].slice(0, 4)}년부터 ${data.period[1].slice(0, 4)}년까지`;
  const later = followUp ? ` 문제와 조치를 알린 공시 가운데 ${followUp}건은 이미 알린 일의 후속 공시입니다.` : "";
  const head = [el("h2", { text: company.name }),
    el("p", { class: "muted", text: `종목코드는 ${company.stock_code}이고 ${MARKETS[company.market] ?? "시장 구분은 알 수 없습니다"}. ${span} 주요 경영 공시 ${behaviour}건, 기업이 알린 문제 ${told}건, 거래소가 내린 조치 ${taken}건이 나왔습니다.${later}` })];
  const legend = el("p", { class: "legend" }, el("span", { class: "key" }), "주요 경영 공시 ", el("span", { class: "key watch" }), "기업이 알린 문제와 거래소가 내린 조치 ", el("span", { class: "key watch follow-up" }), "후속 공시");
  const body = company.events.length
    ? [legend, timeline(company.events), terms(company.events), ...table(company.events)]
    : [el("p", { text: "이 기간에는 주요 경영 공시도 없고 기업이 알린 문제나 거래소가 내린 조치도 없습니다. 정기보고서 같은 다른 공시는 이 화면에 나오지 않습니다. 공시가 없어도 기업에 문제가 있을 수 있습니다." })];
  result.replaceChildren(...head, ...body);
  document.title = `${company.name} 공시 이력 | RiskGraph`;
  if (remember) history.pushState({}, "", `?c=${company.stock_code}`);
}

function lookUp(query, remember = true) {
  const found = search(data.companies, query);
  if (found.length === 1) return showCompany(found[0], remember);
  if (!found.length) return result.replaceChildren(el("p", { text: "입력한 이름이나 종목코드와 맞는 기업이 없습니다. 지금 쓰는 이름이나 종목코드 여섯 자리로 다시 찾으면 됩니다." }));
  const choices = found.map((company) => {
    const button = el("button", { type: "button", text: option(company) });
    button.addEventListener("click", () => showCompany(company));
    return el("li", {}, button);
  });
  result.replaceChildren(el("p", { text: `기업 ${found.length}곳을 찾았습니다. 아래에서 하나를 고르면 됩니다.` }), el("ul", { class: "choices" }, ...choices));
}

// The landing board: the companies with the most kinds of trouble and measure in the latest year of the data.
function board() {
  const year = data.period[1].slice(0, 4);
  const withDelisted = document.getElementById("with-delisted").checked;
  const rows = ranking(data.companies, data.kinds, year, withDelisted);
  const among = withDelisted ? "상장폐지된 기업까지 포함하면" : "지금 상장된 기업 가운데";
  document.getElementById("ranking-note").textContent = `아래 ${TOP_RANKS}곳은 ${year}년 한 해 동안 문제와 조치를 알린 공시의 종류가 가장 많았던 기업입니다. '문제'는 기업이 스스로 알린 일입니다. 횡령 혐의나 회생절차(법원이 빚을 조정해 기업을 살리는 절차)가 그 예입니다. '조치'는 거래소가 기업에 내린 결정입니다. 관리종목(상장폐지 우려가 있는 종목) 지정이나 주식 거래 정지가 그 예입니다. ${among} ${year}년에 이런 공시가 한 건 이상 있었던 곳은 ${rows.length}곳입니다. 아래 표는 그중 상위 ${TOP_RANKS}곳입니다. 기업 이름을 누르면 그 기업의 공시 이력이 아래에 열립니다.`;
  const lines = rows.slice(0, TOP_RANKS).map((row, index) => {
    const open = el("button", { type: "button", text: row.company.name });
    open.addEventListener("click", () => { showCompany(row.company); result.scrollIntoView({ block: "start" }); result.focus({ preventScroll: true }); });
    return el("tr", {}, el("td", { class: "day", text: `${index + 1}` }), el("td", {}, open),
      el("td", {}, ...row.kinds.flatMap((kind) => [el("span", { class: "kind watch", text: data.kinds[kind].label }), " "])),
      el("td", { class: "day", text: `${row.count}건` }), el("td", { class: "day", text: row.last }));
  });
  document.getElementById("ranking").replaceChildren(
    el("caption", { text: `${year}년 순위입니다. 순위는 공시 종류가 많은 순서로, 종류 수가 같으면 건수가 많은 순서로 매겼습니다.` }),
    el("thead", {}, el("tr", {}, ...["순위", "기업", "공시 종류", "공시 건수", `${year}년 마지막 공시일`].map((name) => el("th", { scope: "col", text: name })))),
    el("tbody", {}, ...lines));
  return rows;
}

function fromAddress() {
  const code = new URLSearchParams(location.search).get("c");
  lookUp(code || board()[0]?.company.stock_code || "215600", false);  // the top of the board, so the page never opens empty
}

async function start() {
  try {
    const answer = await fetch("data.json");
    if (!answer.ok) throw new Error(answer.status);
    data = await answer.json();
  } catch {
    const again = el("button", { type: "button", text: "다시 시도" });
    again.addEventListener("click", start);
    document.getElementById("coverage").textContent = "공시 자료를 불러오지 못했습니다.";
    return result.replaceChildren(el("p", { text: "공시 자료를 불러오지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도하면 됩니다." }), again);
  }
  const withEvents = data.companies.filter((company) => company.events.length).length;
  const month = (day) => `${day.slice(0, 4)}년 ${Number(day.slice(5, 7))}월`;
  const total = data.companies.length.toLocaleString("ko-KR");
  document.getElementById("coverage").textContent = `이 화면에는 상장사 ${total}곳이 ${month(data.period[0])}부터 ${month(data.period[1])}까지 낸 공시의 제목이 들어 있습니다. 나중에 상장폐지된 기업도 들어 있습니다. 모은 공시는 주요사항보고, 지분공시, 거래소공시 세 갈래입니다. 사업보고서처럼 해마다 또는 분기마다 내는 정기보고서와 ${Number(data.period[1].slice(0, 4)) + 1}년 이후 공시는 없습니다. ${total}곳 가운데 ${withEvents.toLocaleString("ko-KR")}곳에 아래에서 설명하는 세 가지 공시가 한 건 이상 있습니다.`;
  document.getElementById("all-terms").replaceChildren(...Object.values(data.kinds).flatMap((term) => [el("dt", { text: `${term.label} (${term.lane})` }), el("dd", { text: term.plain })]));
  document.getElementById("companies").replaceChildren(...data.companies.map((company) => el("option", { value: option(company) })));
  board();
  fromAddress();
}

document.getElementById("lookup").addEventListener("submit", (event) => {
  event.preventDefault();
  lookUp(document.getElementById("query").value);
  result.focus();
});
for (const button of document.querySelectorAll(".examples button")) button.addEventListener("click", () => lookUp(button.dataset.code));
document.getElementById("with-delisted").addEventListener("change", board);
window.addEventListener("popstate", fromAddress);
start();
