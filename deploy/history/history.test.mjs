import assert from "node:assert/strict";
import { test } from "node:test";
import { counts, marks, search } from "./history.mjs";

const companies = [
  { name: "가나전자", stock_code: "000010", market: "K", events: [] },
  { name: "가나화학", stock_code: "000020", market: "Y", events: [] },
  { name: "다라", stock_code: "000030", market: "E", events: [] },
];
const kinds = { lending: { label: "금전대여 결정", lane: "타인 지원" }, embezzlement: { label: "횡령 및 배임", lane: "주의 사건" } };

test("a query finds a company by its listed option, its stock code or part of its name", () => {
  assert.deepEqual(search(companies, "가나화학 (000020)").map((c) => c.stock_code), ["000020"]);
  assert.deepEqual(search(companies, " 000030 ").map((c) => c.name), ["다라"]);
  assert.deepEqual(search(companies, "가나").map((c) => c.name), ["가나전자", "가나화학"]);
  assert.deepEqual(search(companies, "없는회사"), []);
  assert.deepEqual(search(companies, "  "), []);
});

test("events are counted apart as behaviour filings and watch events", () => {
  const events = [["2022-01-05", "lending", "금전대여결정", "1", ""], ["2023-03-02", "embezzlement", "횡령ㆍ배임혐의발생", "2", ""]];
  assert.deepEqual(counts(events, kinds), { behaviour: 1, watch: 1 });
});

test("a mark sits at its day along the period and in the lane of its kind", () => {
  const lanes = ["지배권", "자금 조달", "타인 지원", "영업", "주의 사건"];
  const [first, last] = marks([["2019-01-01", "lending", "t", "1", ""], ["2023-12-31", "embezzlement", "t", "2", ""]], kinds, ["2019-01-02", "2023-12-29"], lanes);
  assert.equal(first.along, 0);
  assert.equal(last.along, 1);
  assert.deepEqual([first.lane, last.lane, first.watch, last.watch], [2, 4, false, true]);
});
