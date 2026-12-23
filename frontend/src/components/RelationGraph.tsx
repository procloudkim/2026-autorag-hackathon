import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
import { displayLabel, treeLayout } from "../lib/graphLayout";
import type { Relation } from "../types";

interface Props {
  company: string;
  relations: Relation[];
  selectedEvidenceId: string | null;
  onSelectEvidence: (evidenceId: string) => void;
}

const GRAPH_STYLE = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "font-size": 11,
      "font-family": "Pretendard, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif",
      color: "#0F1B2D",
      "text-wrap": "wrap",
      "text-max-width": "120px",
      "text-valign": "bottom",
      "text-margin-y": 4,
      "text-background-color": "#FFFFFF",
      "text-background-opacity": 0.85,
      "text-background-padding": "1px",
      "background-color": "#FFFFFF",
      "border-width": 1,
      "border-color": "#6B7A90",
      width: 14,
      height: 14,
    },
  },
  {
    selector: "node[?focus]",
    style: { "background-color": "#1F4E79", "border-color": "#1F4E79", width: 22, height: 22, "font-weight": 600 },
  },
  // 위쪽 호의 노드는 이름표를 위에 두어 아래로 나가는 연결선 이름을 가리지 않게 합니다.
  { selector: "node[?labelAbove]", style: { "text-valign": "top", "text-margin-y": -4 } },
  {
    selector: "node[role = 'document']",
    style: { color: "#3B4A5E", "text-max-width": "150px", "border-color": "#B8C1CE" },
  },
  {
    selector: "node[role = 'section']",
    style: {
      width: 8,
      height: 8,
      "border-color": "#B8C1CE",
      color: "#6B7A90",
      "font-size": 10,
      "text-wrap": "ellipsis",
      "text-max-width": "150px",
      "text-halign": "right",
      "text-valign": "center",
      "text-margin-x": 4,
      "text-margin-y": 0,
      "text-background-opacity": 0,
    },
  },
  {
    selector: "edge",
    style: {
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.8,
      width: 1.5,
      "line-color": "#1F4E79",
      "target-arrow-color": "#1F4E79",
      label: "data(label)",
      "font-size": 9,
      "font-family": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
      color: "#3B4A5E",
      "text-wrap": "wrap",
      "text-background-color": "#FFFFFF",
      "text-background-opacity": 0.92,
      "text-background-padding": "2px",
      "text-rotation": "autorotate",
      "control-point-step-size": 64,
    },
  },
  {
    selector: "edge[kindOfPath = 'provenance']",
    style: {
      "line-style": "dashed",
      width: 1,
      "line-color": "#B8C1CE",
      "target-arrow-color": "#B8C1CE",
      label: "",
    },
  },
  {
    selector: "edge[stance = 'mitigation']",
    style: { "line-color": "#0F766E", "target-arrow-color": "#0F766E" },
  },
  { selector: "edge.is-picked", style: { width: 3, "line-color": "#0F1B2D", "target-arrow-color": "#0F1B2D" } },
];

// 관계 종류 식별자는 원문 그대로 보여 주되 긴 이름은 밑줄 경계에서 두 줄로 나눕니다.
function wrapKind(kind: string): string {
  if (kind.length <= 22) return kind;
  const parts = kind.split("_");
  let head = "";
  let index = 0;
  while (index < parts.length - 1 && (head + parts[index]).length < kind.length / 2) {
    head += `${parts[index]}_`;
    index += 1;
  }
  return `${head}\n${parts.slice(index).join("_")}`;
}

// 이 수보다 노드가 많으면 호 배치 대신 열 배치를 씁니다.
const ARC_NODE_LIMIT = 8;
const GRAPH_HEIGHT = 340;
const GRAPH_MAX_HEIGHT = 620;

const FIT_PADDING = 40;
// 열 배치는 이미 그림 영역에 맞춰 계산하므로 여백을 줄여 글자가 작아지지 않게 합니다.
const TREE_FIT_PADDING = 12;

function fitGraph(graph: cytoscape.Core, padding: number) {
  if (graph.elements().length === 0) return;
  graph.fit(undefined, padding);
  if (graph.zoom() > 1.15) {
    graph.zoom(1.15);
    graph.center();
  }
}

export function RelationGraph({ company, relations, selectedEvidenceId, onSelectEvidence }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<cytoscape.Core | null>(null);
  const paddingRef = useRef(FIT_PADDING);
  const selectRef = useRef(onSelectEvidence);
  selectRef.current = onSelectEvidence;
  const [showProvenance, setShowProvenance] = useState(false);

  const riskCount = useMemo(() => relations.filter((item) => item.path_kind === "risk").length, [relations]);
  const provenanceOnly = riskCount === 0 && relations.length > 0;
  const visible = useMemo(
    () => (showProvenance || provenanceOnly ? relations : relations.filter((item) => item.path_kind === "risk")),
    [relations, showProvenance, provenanceOnly],
  );

  // 열 배치는 가장 긴 열에 맞춰 그림 영역을 늘립니다. 너무 길면 상한에서 멈추고 축소해 맞춰요.
  const graphHeight = useMemo(() => {
    const names = new Set(visible.flatMap((item) => [item.from, item.to]));
    if (!names.has(company) || names.size - 1 <= ARC_NODE_LIMIT) return GRAPH_HEIGHT;
    return Math.min(treeLayout(company, visible, 640, new Set(visible.filter((item) => item.path_kind === "risk").flatMap((item) => [item.from, item.to]))).height, GRAPH_MAX_HEIGHT);
  }, [visible, company]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const graph = cytoscape({
      container,
      style: GRAPH_STYLE as never,
      minZoom: 0.2,
      maxZoom: 2.5,
    });
    graphRef.current = graph;
    graph.on("tap", "edge", (event) => {
      const evidenceId = event.target.data("evidenceId") as string | undefined;
      if (evidenceId) selectRef.current(evidenceId);
    });
    const refit = () => {
      graph.resize();
      fitGraph(graph, paddingRef.current);
    };
    const observer = new ResizeObserver(refit);
    observer.observe(container);
    window.addEventListener("resize", refit);
    return () => {
      window.removeEventListener("resize", refit);
      observer.disconnect();
      graph.destroy();
      graphRef.current = null;
    };
  }, []);

  useEffect(() => {
    const graph = graphRef.current;
    if (!graph) return;
    const names = new Set<string>();
    for (const item of visible) {
      names.add(item.from);
      names.add(item.to);
    }
    const hasRoot = names.has(company);
    const ring = [...names].filter((name) => !hasRoot || name !== company);
    // 출처 연결까지 표시하면 노드가 많아 기업, 문서, 원문 구간을 왼쪽에서 오른쪽 열로 펼칩니다.
    const riskNames = new Set<string>();
    for (const item of visible) {
      if (item.path_kind !== "risk") continue;
      riskNames.add(item.from);
      riskNames.add(item.to);
    }
    const container = containerRef.current;
    const width = Math.max(container?.clientWidth ?? 0, 640);
    const height = Math.max(container?.clientHeight ?? 0, 320);
    const tree = hasRoot && ring.length > ARC_NODE_LIMIT ? treeLayout(company, visible, width, riskNames) : null;
    const roleOf = (name: string) => {
      if (!tree || name === company || riskNames.has(name)) return "entity";
      return tree.depths[name] >= 2 ? "section" : "document";
    };
    const edges = visible.map((item, index) => ({
      group: "edges" as const,
      data: {
        id: `e:${index}`,
        source: `n:${item.from}`,
        target: `n:${item.to}`,
        label: wrapKind(item.kind),
        kindOfPath: item.path_kind,
        stance: item.stance,
        evidenceId: item.evidence_id,
      },
    }));
    const centerX = width / 2;
    const centerY = height / 2;
    const radiusX = Math.max(width / 2 - 130, 160);
    const radiusY = Math.max(height / 2 - 56, 96);
    const positions: Record<string, { x: number; y: number }> = {};
    if (tree) {
      for (const [name, point] of Object.entries(tree.positions)) positions[`n:${name}`] = point;
    } else if (hasRoot) {
      // 선택한 기업을 왼쪽에 두고 나머지를 오른쪽 호에 배치해 연결선이 기업 노드를 가로지르지 않게 합니다.
      positions[`n:${company}`] = { x: 120, y: centerY };
      const reach = Math.max(width - 300, 280);
      ring.forEach((name, index) => {
        const angle = (-75 + (150 * (index + 0.5)) / Math.max(ring.length, 1)) * (Math.PI / 180);
        positions[`n:${name}`] = { x: 120 + reach * Math.cos(angle), y: centerY + radiusY * Math.sin(angle) };
      });
    } else {
      ring.forEach((name, index) => {
        const angle = Math.PI / 5 + (2 * Math.PI * index) / Math.max(ring.length, 1);
        positions[`n:${name}`] = { x: centerX + radiusX * Math.cos(angle), y: centerY + radiusY * Math.sin(angle) };
      });
    }
    const nodes = [...names].map((name) => ({
      group: "nodes" as const,
      data: {
        id: `n:${name}`,
        label: displayLabel(name),
        focus: name === company,
        role: roleOf(name),
        labelAbove: tree
          ? name !== company && riskNames.has(name)
          : hasRoot && name !== company && positions[`n:${name}`].y < centerY - radiusY / 2,
      },
    }));
    graph.elements().remove();
    graph.add([...nodes, ...edges]);
    graph.layout({ name: "preset", positions, fit: false }).run();
    paddingRef.current = tree ? TREE_FIT_PADDING : FIT_PADDING;
    fitGraph(graph, paddingRef.current);
  }, [visible, company]);

  useEffect(() => {
    const graph = graphRef.current;
    if (!graph) return;
    graph.edges().removeClass("is-picked");
    if (selectedEvidenceId) {
      graph.edges().filter((edge) => edge.data("evidenceId") === selectedEvidenceId).addClass("is-picked");
    }
  }, [selectedEvidenceId, visible]);

  return (
    <section className="panel" aria-labelledby="graph-title">
      <div className="panel-head">
        <h2 id="graph-title" className="panel-title">
          관계 그래프
        </h2>
        <label className="flex items-center gap-2 text-xs text-ink-2">
          <input
            type="checkbox"
            checked={showProvenance || provenanceOnly}
            disabled={provenanceOnly}
            onChange={(event) => setShowProvenance(event.target.checked)}
          />
          출처 연결 보기
        </label>
      </div>
      <p className="px-3 pt-2 text-xs text-muted">
        스냅샷의 기준일 이내 관계입니다. 질문 분석의 두 단계 경로는 Neo4j에서 조회합니다.
      </p>
      {provenanceOnly && (
        <p className="px-3 pt-1 text-xs text-ink-2">
          이 기준일에는 공시에서 추출한 관계가 없어 출처 연결만 표시합니다.
        </p>
      )}
      {relations.length === 0 && <p className="px-3 pt-1 text-xs text-ink-2">표시할 관계가 없습니다.</p>}
      <div
        ref={containerRef}
        className={visible.length === 0 ? "hidden" : "w-full"}
        style={visible.length === 0 ? undefined : { height: graphHeight }}
        role="img"
        aria-label={`관계 그래프. 표시 중인 관계 ${visible.length}건. 연결선을 선택하면 근거 패널에 원문이 열립니다.`}
      />
      <div className="flex flex-wrap items-center gap-4 border-t border-line px-3 py-2 text-xs text-ink-2">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-3 w-3 rounded-full bg-accent" aria-hidden="true" />
          선택한 기업
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0 w-6 border-t-2 border-accent" aria-hidden="true" />
          공시 추출 관계 <span className="tnum">{riskCount}</span>
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0 w-6 border-t-2 border-[#0F766E]" aria-hidden="true" />
          그중 반증 및 완화
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0 w-6 border-t border-dashed border-muted" aria-hidden="true" />
          출처 연결 <span className="tnum">{relations.length - riskCount}</span>
        </span>
      </div>
    </section>
  );
}
