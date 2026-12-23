import { describe, expect, it } from "vitest";
import { displayLabel, treeLayout } from "./graphLayout";

const links = [
  { from: "신라젠", to: "사업보고서 [DART-20190401004453]" },
  { from: "사업보고서 [DART-20190401004453]", to: "1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 0:900]" },
  { from: "사업보고서 [DART-20190401004453]", to: "1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 900:1800]" },
  { from: "신라젠", to: "분기보고서 [DART-20190515001890]" },
  { from: "분기보고서 [DART-20190515001890]", to: "4. 주식의 총수 등 [DART-20190515001890-e7-ce163e89f549, 0:671]" },
  { from: "신라젠", to: "신라젠 제30회 전환사채" },
  { from: "신라젠 제30회 전환사채", to: "펙사벡 임상 무용성 평가" },
  { from: "펙사벡 임상 무용성 평가", to: "긍정적 평가 시 수익률 유지" },
];

describe("그래프 노드 표시 이름", () => {
  it("문서 노드는 접수번호 묶음을 떼고 제목만 보인다", () => {
    expect(displayLabel("사업보고서 [DART-20190401004453]")).toBe("사업보고서");
  });

  it("원문 구간 노드는 제목과 문자 구간만 보인다", () => {
    expect(displayLabel("1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 900:1800]")).toBe(
      "1. 요약재무정보 900:1800",
    );
  });

  it("묶음이 없는 이름은 그대로 둔다", () => {
    expect(displayLabel("신라젠 제30회 전환사채")).toBe("신라젠 제30회 전환사채");
    expect(displayLabel("[DART-1]")).toBe("[DART-1]");
  });
});

describe("출처 연결 나무 배치", () => {
  const layout = treeLayout("신라젠", links, 730);
  const at = (name: string) => layout.positions[name];

  it("선택한 기업에서 멀어질수록 오른쪽 열에 둔다", () => {
    expect(layout.depths["신라젠"]).toBe(0);
    expect(layout.depths["사업보고서 [DART-20190401004453]"]).toBe(1);
    expect(layout.depths["펙사벡 임상 무용성 평가"]).toBe(2);
    expect(layout.depths["긍정적 평가 시 수익률 유지"]).toBe(3);
    expect(at("신라젠").x).toBeLessThan(at("분기보고서 [DART-20190515001890]").x);
    expect(at("사업보고서 [DART-20190401004453]").x).toBe(at("분기보고서 [DART-20190515001890]").x);
    expect(at("분기보고서 [DART-20190515001890]").x).toBeLessThan(
      at("4. 주식의 총수 등 [DART-20190515001890-e7-ce163e89f549, 0:671]").x,
    );
    expect(at("펙사벡 임상 무용성 평가").x).toBeLessThan(at("긍정적 평가 시 수익률 유지").x);
  });

  it("같은 열의 노드는 이름표가 겹치지 않을 만큼 세로로 떨어진다", () => {
    const byColumn = new Map<number, number[]>();
    for (const [name, point] of Object.entries(layout.positions)) {
      byColumn.set(layout.depths[name], [...(byColumn.get(layout.depths[name]) ?? []), point.y]);
    }
    for (const ys of byColumn.values()) {
      const sorted = [...ys].sort((a, b) => a - b);
      for (let index = 1; index < sorted.length; index += 1) {
        expect(sorted[index] - sorted[index - 1]).toBeGreaterThanOrEqual(18);
      }
    }
  });

  it("자식 노드는 부모 순서를 따라 놓여 연결선이 엇갈리지 않는다", () => {
    expect(at("1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 0:900]").y).toBeLessThan(
      at("1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 900:1800]").y,
    );
    expect(at("1. 요약재무정보 [DART-20190401004453-e12-a6df6878eb1f, 900:1800]").y).toBeLessThan(
      at("4. 주식의 총수 등 [DART-20190515001890-e7-ce163e89f549, 0:671]").y,
    );
  });

  it("모든 노드가 그림 영역 안에 있고 열이 길수록 높이가 늘어난다", () => {
    for (const point of Object.values(layout.positions)) {
      expect(point.x).toBeGreaterThan(0);
      expect(point.x).toBeLessThan(730);
      expect(point.y).toBeGreaterThan(0);
      expect(point.y).toBeLessThan(layout.height);
    }
    const many = Array.from({ length: 40 }, (_, index) => ({ from: "문서 [DART-1]", to: `구간 [DART-1-e1, ${index}:${index + 1}]` }));
    const tall = treeLayout("신라젠", [{ from: "신라젠", to: "문서 [DART-1]" }, ...many], 730);
    expect(tall.height).toBeGreaterThan(layout.height);
    expect(tall.height).toBeGreaterThanOrEqual(40 * 18);
  });

  it("앞세울 노드는 각 열의 맨 위 같은 줄에 놓아 원문 구간 이름표와 겹치지 않게 한다", () => {
    const lead = new Set(["신라젠 제30회 전환사채", "펙사벡 임상 무용성 평가", "긍정적 평가 시 수익률 유지"]);
    const led = treeLayout("신라젠", links, 730, lead);
    const top = led.positions["신라젠 제30회 전환사채"].y;

    expect(led.positions["펙사벡 임상 무용성 평가"].y).toBe(top);
    expect(led.positions["긍정적 평가 시 수익률 유지"].y).toBe(top);
    for (const [name, point] of Object.entries(led.positions)) {
      if (name !== "신라젠" && !lead.has(name)) expect(point.y - top).toBeGreaterThanOrEqual(18);
    }
  });

  it("기업에서 닿지 않는 노드도 빠뜨리지 않는다", () => {
    const loose = treeLayout("신라젠", [...links, { from: "외딴 문서", to: "외딴 구간" }], 730);
    expect(loose.positions["외딴 문서"]).toBeDefined();
    expect(loose.positions["외딴 구간"]).toBeDefined();
  });
});
