import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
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
      "font-family": "Pretendard Variable, Pretendard, Apple SD Gothic Neo, Malgun Gothic, sans-serif",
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

function fitGraph(graph: cytoscape.Core) {
  if (graph.elements().length === 0) return;
  graph.fit(undefined, 40);
  if (graph.zoom() > 1.15) {
    graph.zoom(1.15);
    graph.center();
  }
}

export function RelationGraph({ company, relations, selectedEvidenceId, onSelectEvidence }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<cytoscape.Core | null>(null);
  const selectRef = useRef(onSelectEvidence);
  selectRef.current = onSelectEvidence;
  const [showProvenance, setShowProvenance] = useState(false);

  const riskCount = useMemo(() => relations.filter((item) => item.path_kind === "risk").length, [relations]);
  const provenanceOnly = riskCount === 0 && relations.length > 0;
  const visible = useMemo(
    () => (showProvenance || provenanceOnly ? relations : relations.filter((item) => item.path_kind === "risk")),
    [relations, showProvenance, provenanceOnly],
  );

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
      fitGraph(graph);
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
    const nodes = [...names].map((name) => ({
      group: "nodes" as const,
      data: { id: `n:${name}`, label: name, focus: name === company },
    }));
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
    graph.elements().remove();
    graph.add([...nodes, ...edges]);
    const hasRoot = names.has(company);
    const container = containerRef.current;
    const width = Math.max(container?.clientWidth ?? 0, 640);
    const height = Math.max(container?.clientHeight ?? 0, 320);
    const centerX = width / 2;
    const centerY = height / 2;
    const ring = [...names].filter((name) => !hasRoot || name !== company);
    const radiusX = Math.max(width / 2 - 130, 160);
    const radiusY = Math.max(height / 2 - 56, 96);
    const positions: Record<string, { x: number; y: number }> = {};
    if (hasRoot) {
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
    if (hasRoot && ring.length > 8) {
      // 출처 연결까지 표시하면 노드가 많아 선택한 기업을 중심으로 한 동심원 배치를 씁니다.
      graph
        .layout({
          name: "concentric",
          concentric: (node: { data: (key: string) => unknown }) => (node.data("focus") ? 2 : 1),
          levelWidth: () => 1,
          minNodeSpacing: 36,
          avoidOverlap: true,
          fit: false,
        } as never)
        .run();
    } else {
      graph.layout({ name: "preset", positions, fit: false }).run();
    }
    fitGraph(graph);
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
        className="h-[340px] w-full"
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
          <span className="inline-block h-0 w-6 border-t-2" style={{ borderTopColor: "#0F766E" }} aria-hidden="true" />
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
