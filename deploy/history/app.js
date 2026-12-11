import { LANES, counts, marks, option, search, years } from "./history.mjs";

const SVG = "http://www.w3.org/2000/svg";
const MARKETS = { Y: "유가증권", K: "코스닥", N: "코넥스", E: "상장폐지 또는 기타" };
const LEFT = 72, RIGHT = 16, LANE = 34, TOP = 12, FIRST_ROWS = 30;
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
const described = ([day, kind, title, , size]) => `${day} ${data.kinds[kind].label}${size ? `, ${size}` : ""}: ${title}`;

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
  const svg = el("svg", { viewBox: `0 0 ${WIDTH} ${height}`, role: "group", "aria-label": "공시 이력 타임라인. 같은 내용이 아래 표에 있습니다.", class: "timeline" });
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
      ? el("rect", { svg: true, x: x - 5, y: y - 5, width: 10, height: 10, transform: `rotate(45 ${x} ${y})`, class: "mark watch" })
      : el("circle", { svg: true, cx: x, cy: y, r: 5, class: "mark" });
    const link = el("a", { svg: true, href: original(mark.event[3]), target: "_blank", rel: "noopener", "aria-label": described(mark.event), "data-tip": described(mark.event) }, shape);
    for (const [name, handler] of [["mouseenter", showTip], ["focus", showTip], ["mouseleave", () => { tip.hidden = true; }], ["blur", () => { tip.hidden = true; }]]) link.addEventListener(name, handler);
    svg.append(link);
  }
  return svg;
}

function table(events) {
  const rows = [...events].reverse().map(([day, kind, title, receipt, size], index) => el("tr", index < FIRST_ROWS ? {} : { hidden: "" },
    el("td", { class: "day", text: day }),
    el("td", {}, el("span", { class: data.kinds[kind].lane === "주의 사건" ? "kind watch" : "kind", text: data.kinds[kind].label })),
    el("td", {}, el("a", { href: original(receipt), target: "_blank", rel: "noopener", text: title }), el("span", { class: "muted", text: " (DART 원문)" })),
    el("td", { class: "size", text: size })));
  const list = el("table", {},
    el("caption", { text: "최근 공시부터. 크기 값은 본문을 읽은 공시에만 있습니다." }),
    el("thead", {}, el("tr", {}, ...["날짜", "구분", "공시 제목", "크기 값"].map((name) => el("th", { scope: "col", text: name })))),
    el("tbody", {}, ...rows));
  if (rows.length <= FIRST_ROWS) return [list];
  const more = el("button", { type: "button", class: "more", text: `이전 공시 ${rows.length - FIRST_ROWS}건 더 보기` });
  more.addEventListener("click", () => { rows.forEach((row) => row.removeAttribute("hidden")); more.remove(); });
  return [list, more];
}

function showCompany(company, remember = true) {
  const { behaviour, watch } = counts(company.events, data.kinds);
  const head = [el("h2", { text: company.name }),
    el("p", { class: "muted", text: `종목코드 ${company.stock_code}, ${MARKETS[company.market] ?? company.market}. ${data.period[0].slice(0, 4)}년부터 ${data.period[1].slice(0, 4)}년까지 행동 공시 ${behaviour}건, 주의 사건 ${watch}건.` })];
  const body = company.events.length
    ? [el("p", { class: "legend" }, el("span", { class: "key" }), "행동 공시 ", el("span", { class: "key watch" }), "주의 사건"), timeline(company.events), ...table(company.events)]
    : [el("p", { text: "이 기간에 해당하는 공시 제목이 없습니다. 공시가 없다는 것이 문제가 없다는 뜻은 아닙니다." })];
  result.replaceChildren(...head, ...body);
  document.title = `${company.name} 공시 이력 | RiskGraph`;
  if (remember) history.pushState({}, "", `?c=${company.stock_code}`);
}

function lookUp(query, remember = true) {
  const found = search(data.companies, query);
  if (found.length === 1) return showCompany(found[0], remember);
  if (!found.length) return result.replaceChildren(el("p", { text: `"${query.trim()}"에 맞는 기업을 찾지 못했습니다. 상장사의 현재 이름이나 종목코드 여섯 자리로 다시 찾아 주세요.` }));
  const choices = found.map((company) => {
    const button = el("button", { type: "button", text: option(company) });
    button.addEventListener("click", () => showCompany(company));
    return el("li", {}, button);
  });
  result.replaceChildren(el("p", { text: `${found.length}곳이 맞습니다. 하나를 골라 주세요.` }), el("ul", { class: "choices" }, ...choices));
}

function fromAddress() {
  const code = new URLSearchParams(location.search).get("c");
  lookUp(code || "215600", false);  // the first verified case, so the page never opens empty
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
    return result.replaceChildren(el("p", { text: "자료를 불러오지 못했습니다. 연결을 확인하고 다시 시도해 주세요." }), again);
  }
  const withEvents = data.companies.filter((company) => company.events.length).length;
  document.getElementById("coverage").textContent = `${data.period[0]}부터 ${data.period[1]}까지 상장사 ${data.companies.length.toLocaleString("ko-KR")}곳(상장폐지 포함)의 공시 제목에서 찾았습니다. ${withEvents.toLocaleString("ko-KR")}곳에 한 건 이상 있어요. 판정이나 점수가 아니라 기록입니다.`;
  document.getElementById("companies").replaceChildren(...data.companies.map((company) => el("option", { value: option(company) })));
  fromAddress();
}

document.getElementById("lookup").addEventListener("submit", (event) => {
  event.preventDefault();
  lookUp(document.getElementById("query").value);
  result.focus();
});
for (const button of document.querySelectorAll(".examples button")) button.addEventListener("click", () => lookUp(button.dataset.code));
window.addEventListener("popstate", fromAddress);
start();
