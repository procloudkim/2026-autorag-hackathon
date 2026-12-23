import assert from "node:assert/strict";
import { test } from "node:test";
import { counts, glossary, marks, ranking, search, yearEnding } from "./history.mjs";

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

test("the historical case name finds its stock code without overriding a current exact match", () => {
  const renamed = { name: "블루산업개발", stock_code: "006740" };
  const current = { name: "영풍제지", stock_code: "000010" };
  assert.deepEqual(search([renamed], " 영풍제지 "), [renamed]);
  assert.deepEqual(search([renamed, current], "영풍제지"), [current]);
  assert.deepEqual(search([renamed], "영풍"), []);
});

test("events are counted apart: management filings, troubles the company told, measures the exchange took", () => {
  assert.deepEqual(counts(events, kinds), { behaviour: 1, told: 2, taken: 1, followUp: 1 });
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

test("the cut-off includes its day, hides tomorrow in the table and ranks, and keeps the original", async () => {
  const { asOf } = await import("./history.mjs");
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
