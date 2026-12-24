import assert from "node:assert/strict";
import { test } from "node:test";
import { asOf, counts, formerName, formerNames, glossary, marks, ranking, search, yearEnding } from "./history.mjs";

const companies = [
  { name: "가나전자", stock_code: "000010", market: "K", events: [] },
  { name: "가나화학", stock_code: "000020", market: "Y", events: [] },
  { name: "다라", stock_code: "000030", market: "E", events: [] },
];
const kinds = {
  lending: { label: "금전대여 결정", lane: "보증과 대여", plain: "빌려주기로 한 결정입니다." },
  rights_issue: { label: "유상증자 결정", lane: "자금 조달", plain: "새 주식을 파는 결정입니다." },
  embezzlement: { label: "횡령, 배임 혐의", lane: "기업이 알린 문제", plain: "혐의 단계입니다." },
  managed_issue: { label: "관리종목 지정", lane: "거래소가 내린 조치", plain: "거래소가 지정합니다." },
};

test("a query finds a company by its listed option, its stock code or part of its name", () => {
  assert.deepEqual(search(companies, "가나화학 (000020)").map((c) => c.stock_code), ["000020"]);
  assert.deepEqual(search(companies, " 000030 ").map((c) => c.name), ["다라"]);
  assert.deepEqual(search(companies, "가나").map((c) => c.name), ["가나전자", "가나화학"]);
  assert.deepEqual(search(companies, "없는회사"), []);
  assert.deepEqual(search(companies, "  "), []);
});

const events = [["2022-01-05", "lending", "금전대여결정", "1", "", 0], ["2023-03-02", "embezzlement", "횡령ㆍ배임혐의발생", "2", "", 0],
  ["2023-06-02", "embezzlement", "횡령ㆍ배임혐의진행사항", "3", "", 1], ["2023-07-02", "managed_issue", "관리종목지정", "4", "", 0]];

const renamed = { name: "블루산업개발", stock_code: "006740", old: [["영풍제지", "2024-03-29"]] };

test("a former name finds its company, by the whole name or a part of it, and says until when it was used", () => {
  assert.deepEqual(search([...companies, renamed], " 영풍제지 "), [renamed]);
  assert.deepEqual(search([...companies, renamed], "영풍"), [renamed]);
  assert.deepEqual(search([renamed], "블루산업개발 (006740)"), [renamed]);
  assert.deepEqual(formerName(renamed, "영풍제지"), ["영풍제지", "2024-03-29"]);
  assert.deepEqual(formerName(renamed, " 영풍 "), ["영풍제지", "2024-03-29"]);
  assert.equal(formerName(renamed, "산업"), undefined);  // found by the name it has now
  assert.equal(formerName(companies[0], "가나"), undefined);
});

test("a name one company has now and another one had before offers both, the present one first", () => {
  const present = { name: "영풍제지", stock_code: "000010" };
  assert.deepEqual(search([renamed, present], "영풍제지"), [present, renamed]);
});

test("a name in use now leads where it always led, without the former names that only contain it", () => {
  const present = { name: "영풍", stock_code: "000670" }, longer = { name: "영풍정밀", stock_code: "000020" };
  assert.deepEqual(search([renamed, present], "영풍"), [present]);
  assert.deepEqual(search([renamed, longer, present], "영풍"), [present, longer]);
  const short = { name: "NC", stock_code: "036570" }, other = { name: "원익QnC", stock_code: "074600" };
  assert.deepEqual(search([other, short], "NC"), [short]);
  assert.deepEqual(search([other, short], "qnc"), [other]);
});

test("a name is found however its spaces and capital letters are typed", () => {
  const renewed = { name: "포스코DX", stock_code: "022100", old: [["포스코 ICT", "2023-03-20"]] };
  const spaced = { name: "CJ ENM", stock_code: "035760" };
  for (const query of ["포스코 ICT", "포스코ICT", " 포스코ict ", "코ict"]) {
    assert.deepEqual(search([spaced, renewed], query), [renewed]);
    assert.deepEqual(formerName(renewed, query), ["포스코 ICT", "2023-03-20"]);
  }
  for (const query of ["포스코 dx", "포스코"]) assert.equal(formerName(renewed, query), undefined);
  assert.deepEqual(search([renewed, spaced], "cjenm"), [spaced]);
  assert.deepEqual(search([renewed, spaced], "  "), []);
});

test("a name copied from a filing with its legal form finds the company, and the form alone finds none", () => {
  const renewed = { name: "포스코DX", stock_code: "022100", old: [["포스코 ICT", "2023-03-20"]] };
  for (const query of ["(주)포스코 ICT", "포스코ICT㈜", "주식회사 포스코ICT", "( 주 ) 포스코DX"]) assert.deepEqual(search([...companies, renewed], query), [renewed]);
  assert.deepEqual(formerName(renewed, "(주)포스코ICT"), ["포스코 ICT", "2023-03-20"]);
  for (const query of ["(주)", "주식회사"]) assert.deepEqual(search([...companies, renewed], query), []);
});

test("whole names come before parts and present names before former ones, twenty in all", () => {
  const many = Array.from({ length: 25 }, (_, index) => ({ name: `가 KMH 지점 ${index}`, stock_code: `1${index}` }));
  const now = { name: "KX", stock_code: "122450", old: [["KMH", "2022-06-27"], ["케이엠에이치", "2022-06-27"]] };
  const partly = { name: "KX하이텍", stock_code: "052900", old: [["KMH하이텍", "2022-06-29"]] };
  const found = search([partly, ...many, now], "KMH");
  assert.equal(found.length, 20);
  assert.deepEqual(found.slice(0, 2), [now, many[0]]);
  assert.deepEqual(search([partly, many[0], now], "KMH"), [now, many[0], partly]);
  assert.deepEqual(formerName(now, "KMH"), ["KMH", "2022-06-27"]);
  assert.deepEqual(formerName(now, "케이엠"), ["케이엠에이치", "2022-06-27"]);
});

test("a company lists each time it changed its name once, with every spelling of the name it gave up", () => {
  const twice = { name: "다올", stock_code: "1", old: [["KTB투자증권", "2022-03-30"], ["케이티비투자증권", "2022-03-30"], ["KTB네트워크", "2008-07-01"]] };
  assert.deepEqual(formerNames(twice), [["KTB투자증권(케이티비투자증권)", "2022-03-30"], ["KTB네트워크", "2008-07-01"]]);
  assert.deepEqual(formerNames(companies[0]), []);
});

test("events are counted apart: management filings, troubles the company told, measures the exchange took, and follow-ups", () => {
  assert.deepEqual(counts(events, kinds), { behaviour: 1, told: 1, taken: 1, followUp: 1 });
});

test("the terms to explain are the kinds this company has, in the order the kinds are listed", () => {
  assert.deepEqual(glossary(events, kinds).map((term) => term.label), ["금전대여 결정", "횡령, 배임 혐의", "관리종목 지정"]);
  assert.equal(glossary(events, kinds)[0].plain, "빌려주기로 한 결정입니다.");
});

test("a mark sits at its day along the period and in the lane of its kind", () => {
  const lanes = ["지배권", "자금 조달", "보증과 대여", "영업", "기업이 알린 문제", "거래소가 내린 조치"];
  const [first, last] = marks([["2019-01-01", "lending", "t", "1", "", 0], ["2023-12-31", "embezzlement", "t", "2", "", 1]], kinds, ["2019-01-02", "2023-12-29"], lanes);
  assert.equal(first.along, 0);
  assert.equal(last.along, 1);
  assert.deepEqual([first.lane, last.lane, first.watch, last.watch, first.followUp, last.followUp], [2, 4, false, true, false, true]);
});

test("the ranking looks at the year that ends on the last day of the data", () => {
  assert.equal(yearEnding("2026-12-11"), "2025-12-12");
  assert.equal(yearEnding("2024-02-29"), "2023-03-01");
});

test("companies are ranked by how many kinds of trouble and measure they had in the period, then by how many filings", () => {
  const filed = (day, kind, followUp = 0) => [day, kind, "t", "r", "", followUp];
  const listed = [
    { name: "가", stock_code: "1", market: "K", events: [filed("2023-01-02", "embezzlement"), filed("2023-02-02", "embezzlement"), filed("2023-03-02", "embezzlement")] },
    { name: "나", stock_code: "2", market: "Y", events: [filed("2023-01-02", "embezzlement"), filed("2023-05-02", "managed_issue"), filed("2023-06-02", "managed_issue", 1)] },
    { name: "다", stock_code: "3", market: "E", events: [filed("2023-01-02", "embezzlement"), filed("2023-05-02", "managed_issue"), filed("2023-07-02", "managed_issue")] },
    { name: "라", stock_code: "4", market: "K", events: [filed("2022-01-02", "embezzlement"), filed("2023-05-02", "lending")] },
  ];
  const rows = ranking(listed, kinds, "2023-01-01", "2023-12-31");
  assert.deepEqual(rows.map((row) => [row.company.name, row.kinds.length, row.count, row.last]), [["나", 2, 2, "2023-05-02"], ["가", 1, 3, "2023-03-02"]]);
  assert.deepEqual(ranking(listed, kinds, "2023-01-01", "2023-12-31", true).map((row) => row.company.name), ["다", "나", "가"]);
  assert.deepEqual(ranking(listed, kinds, "2023-02-01", "2023-12-31").map((row) => [row.company.name, row.count]), [["가", 2], ["나", 1]]);  // delisted companies on request
});

test("the cut-off includes its day, hides tomorrow in the table and ranks, and keeps the original", () => {
  const daily = ["2023-08-17", "2023-08-18"].map((day) => [day, "embezzlement", "공시", day, "", 0]);
  const all = { period: ["2019-01-02", "2023-08-31"], kinds, companies: [{ ...companies[0], events: daily }] };
  const before = asOf(all, "2023-08-17");
  assert.equal(before.period[1], "2023-08-17");
  assert.deepEqual(before.companies[0].events, [daily[0]]);
  assert.equal(ranking(before.companies, kinds, "2023-01-01", "2023-08-31")[0].count, 1);
  assert.equal(asOf(all, "2023-08-18").companies[0].events.length, 2);
  assert.equal(asOf(all, null), all);
  for (const day of ["", "2023-02-29", "2019-01-01", "2023-09-01", "2023-8-17"]) {
    assert.throws(() => asOf(all, day), RangeError);
  }
});

test("a cut-off day knows no later name, and of the name in use that day not when it was given up", () => {
  const company = { name: "라마", stock_code: "1", events: [], old: [["다라", "2025-10-02"], ["나다", "2023-03-30"], ["KTB가", "2020-03-27"], ["케이티비가", "2020-03-27"]] };
  const on = (day) => asOf({ period: ["2019-01-02", "2026-12-11"], companies: [company, companies[0]] }, day).companies;
  assert.deepEqual(formerNames(on("2021-06-30")[0]), [["나다", null], ["KTB가(케이티비가)", "2020-03-27"]]);
  assert.deepEqual(formerNames(on("2020-03-27")[0]), [["KTB가(케이티비가)", null]]);  // the day it was given up it was still in use
  assert.deepEqual(formerNames(on("2025-10-03")[0]), formerNames(company));
  assert.deepEqual(formerNames(on("2021-06-30")[1]), []);
  assert.deepEqual(formerName(on("2021-06-30")[0], "나다"), ["나다", null]);
  assert.deepEqual(search(on("2021-06-30"), "다라"), []);
  assert.deepEqual(search(on("2021-06-30"), "라마").map((found) => found.stock_code), ["1"]);  // today's name stays, as the page says
});
