import { ScatterChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useMemo, useRef } from "react";
import { OTHER_LABEL, patternLabels } from "../lib/format";
import type { WorkspaceDocument } from "../types";

echarts.use([ScatterChart, GridComponent, TooltipComponent, MarkLineComponent, CanvasRenderer]);

const DAY_MS = 86_400_000;

interface Props {
  documents: WorkspaceDocument[];
  asOf: string;
  selectedId: string | null;
  onSelect: (documentId: string) => void;
}

function tooltipNode(title: string, date: string): HTMLElement {
  const box = document.createElement("div");
  box.style.maxWidth = "320px";
  box.style.whiteSpace = "normal";
  const dateLine = document.createElement("div");
  dateLine.textContent = date;
  dateLine.style.color = "#6B7A90";
  dateLine.style.fontSize = "12px";
  const titleLine = document.createElement("div");
  titleLine.textContent = title;
  titleLine.style.fontSize = "13px";
  box.append(dateLine, titleLine);
  return box;
}

export function Timeline({ documents, asOf, selectedId, onSelect }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const selectRef = useRef(onSelect);
  selectRef.current = onSelect;

  const { categories, points } = useMemo(() => {
    const labels: string[] = [];
    const rows: { value: [string, string]; documentId: string; title: string }[] = [];
    for (const item of documents) {
      for (const label of patternLabels(item.patterns)) {
        if (!labels.includes(label)) labels.push(label);
        rows.push({ value: [item.published_at, label], documentId: item.document_id, title: item.title });
      }
    }
    const ordered = labels.filter((label) => label !== OTHER_LABEL).sort((a, b) => a.localeCompare(b, "ko"));
    if (labels.includes(OTHER_LABEL)) ordered.push(OTHER_LABEL);
    return { categories: ordered.reverse(), points: rows };
  }, [documents]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const chart = echarts.init(container);
    chartRef.current = chart;
    chart.on("click", (params) => {
      const data = params.data as { documentId?: string } | undefined;
      if (data?.documentId) selectRef.current(data.documentId);
    });
    const resize = () => chart.resize();
    const observer = new ResizeObserver(resize);
    observer.observe(container);
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const asOfTime = Date.parse(`${asOf}T00:00:00`);
    const times = points.map((point) => Date.parse(`${point.value[0]}T00:00:00`));
    const first = times.length > 0 ? Math.min(...times) : asOfTime - 30 * DAY_MS;
    const padding = Math.max((asOfTime - first) * 0.06, 3 * DAY_MS);
    chart.setOption(
      {
        animation: false,
        textStyle: { fontFamily: "Pretendard, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif" },
        grid: { left: 8, right: 24, top: 28, bottom: 8, containLabel: true },
        tooltip: {
          trigger: "item",
          borderColor: "#D9DEE7",
          backgroundColor: "#FFFFFF",
          extraCssText: "box-shadow:0 1px 2px rgba(15,27,45,0.08);border-radius:4px;",
          formatter: (params: unknown) => {
            const data = (params as { data?: { title?: string; value?: [string, string] } }).data;
            return tooltipNode(data?.title ?? "", data?.value?.[0] ?? "");
          },
        },
        xAxis: {
          type: "time",
          min: first - padding,
          max: asOfTime + padding,
          axisLine: { lineStyle: { color: "#D9DEE7" } },
          axisLabel: { color: "#6B7A90", fontSize: 11, hideOverlap: true, formatter: "{yyyy}-{MM}-{dd}" },
          splitNumber: 5,
          splitLine: { show: true, lineStyle: { color: "#EEF1F5" } },
        },
        yAxis: {
          type: "category",
          data: categories,
          axisTick: { show: false },
          axisLine: { lineStyle: { color: "#D9DEE7" } },
          axisLabel: { color: "#3B4A5E", fontSize: 12, width: 150, overflow: "truncate" },
          splitLine: { show: true, lineStyle: { color: "#EEF1F5" } },
        },
        series: [
          {
            type: "scatter",
            symbolSize: 10,
            cursor: "pointer",
            data: points.map((point) => ({
              ...point,
              itemStyle:
                point.documentId === selectedId
                  ? { color: "#0F1B2D", borderColor: "#0F1B2D", borderWidth: 3, opacity: 1 }
                  : { color: "#1F4E79", borderColor: "#FFFFFF", borderWidth: 1, opacity: 0.78 },
            })),
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: "#0F1B2D", type: "dashed", width: 1 },
              label: { formatter: "분석 기준일", color: "#0F1B2D", fontSize: 12, position: "end" },
              data: [{ xAxis: asOfTime }],
            },
          },
        ],
      },
      true,
    );
  }, [categories, points, asOf, selectedId]);

  const height = Math.max(200, 72 + categories.length * 28);
  return (
    <div
      ref={containerRef}
      style={{ height }}
      role="img"
      aria-label={`공시 타임라인. 기준일 ${asOf} 이내 문서 ${documents.length}건. 아래 표에서 같은 문서를 확인할 수 있습니다.`}
    />
  );
}
