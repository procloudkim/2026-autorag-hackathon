// 관계 그래프의 표시 이름과 출처 연결 배치를 계산합니다. 화면 라이브러리에 의존하지 않아요.

export interface Link {
  from: string;
  to: string;
}

export interface Point {
  x: number;
  y: number;
}

export interface TreeLayout {
  positions: Record<string, Point>;
  depths: Record<string, number>;
  height: number;
}

// 같은 열의 노드 사이 최소 세로 간격입니다. 한 줄 이름표가 겹치지 않는 값이에요.
export const TREE_ROW_GAP = 18;
// 이름표를 위에 얹는 앞줄 노드 사이 간격입니다.
const TREE_LEAD_GAP = 36;
const TREE_MIN_HEIGHT = 340;
const TREE_MARGIN_Y = 28;
const TREE_COLUMN_X = [0.08, 0.34, 0.63, 0.9];

const BRACKET_TAIL = /^(.+?)\s*\[([^\]]*)\]$/;
const CHAR_RANGE = /(\d+:\d+)\s*$/;

// 노드 이름 끝의 식별자 묶음을 떼어 읽을 수 있는 제목만 남깁니다. 원문 구간이면 문자 구간을 덧붙여요.
export function displayLabel(name: string): string {
  const match = BRACKET_TAIL.exec(name);
  if (!match) return name;
  const range = CHAR_RANGE.exec(match[2]);
  return range ? `${match[1]} ${range[1]}` : match[1];
}

function rangeStart(name: string): number {
  const match = /(\d+):\d+\]?\s*$/.exec(name);
  return match ? Number(match[1]) : 0;
}

// 형제 노드는 받은 순서를 지키되, 같은 제목의 원문 구간은 문자 구간 시작 위치 순으로 모읍니다.
function siblingOrder(names: string[]): string[] {
  const groups = new Map<string, string[]>();
  for (const name of names) {
    const title = displayLabel(name).replace(CHAR_RANGE, "").trim();
    groups.set(title, [...(groups.get(title) ?? []), name]);
  }
  return [...groups.values()].flatMap((group) => [...group].sort((a, b) => rangeStart(a) - rangeStart(b)));
}

// 선택한 기업을 왼쪽에 두고 연결 방향을 따라 열을 나눕니다. 자식은 부모 순서대로 놓아 선이 엇갈리지 않게 해요.
export function treeLayout(
  company: string,
  links: Link[],
  width: number,
  lead: ReadonlySet<string> = new Set(),
): TreeLayout {
  const children = new Map<string, string[]>();
  const names: string[] = [];
  const remember = (name: string) => {
    if (!children.has(name)) {
      children.set(name, []);
      names.push(name);
    }
  };
  remember(company);
  for (const link of links) {
    remember(link.from);
    remember(link.to);
    const list = children.get(link.from) as string[];
    if (link.from !== link.to && !list.includes(link.to)) list.push(link.to);
  }

  const depths: Record<string, number> = {};
  const columns: string[][] = [];
  const place = (name: string, depth: number) => {
    const column = Math.min(depth, TREE_COLUMN_X.length - 1);
    depths[name] = depth;
    (columns[column] ??= []).push(name);
  };
  const walk = (root: string, rootDepth: number) => {
    place(root, rootDepth);
    let level = [root];
    while (level.length > 0) {
      const nextLevel: string[] = [];
      for (const parent of level) {
        const ordered = siblingOrder((children.get(parent) ?? []).filter((name) => depths[name] === undefined));
        for (const child of ordered) {
          if (depths[child] !== undefined) continue;
          place(child, depths[parent] + 1);
          nextLevel.push(child);
        }
      }
      level = nextLevel;
    }
  };
  walk(company, 0);
  // 기업에서 닿지 않는 노드는 문서 열에서 시작해 같은 규칙으로 놓습니다.
  for (const name of names) {
    if (depths[name] === undefined) walk(name, 1);
  }

  // 앞세울 노드(공시 추출 관계의 개체)는 각 열 맨 위 줄에 넉넉한 간격으로 두고, 나머지를 그 아래에 고르게 폅니다.
  const split = columns.map((column, index) => {
    const names = column ?? [];
    const leading = index === 0 ? [] : names.filter((name) => lead.has(name));
    return { leading, rest: names.filter((name) => !leading.includes(name)) };
  });
  const needed = Math.max(...split.map((part) => part.leading.length * TREE_LEAD_GAP + part.rest.length * TREE_ROW_GAP));
  const height = Math.max(TREE_MIN_HEIGHT, needed + 2 * TREE_MARGIN_Y);
  const positions: Record<string, Point> = {};
  split.forEach((part, index) => {
    const x = Math.round(width * TREE_COLUMN_X[index]);
    part.leading.forEach((name, row) => {
      positions[name] = { x, y: TREE_MARGIN_Y + TREE_ROW_GAP / 2 + row * TREE_LEAD_GAP };
    });
    const start = TREE_MARGIN_Y + part.leading.length * TREE_LEAD_GAP;
    const gap = (height - TREE_MARGIN_Y - start) / Math.max(part.rest.length, 1);
    part.rest.forEach((name, row) => {
      positions[name] = { x, y: Math.round(start + gap * (row + 0.5)) };
    });
  });
  return { positions, depths, height };
}
