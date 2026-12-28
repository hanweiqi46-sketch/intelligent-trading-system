// 每位交易员的投资组合市值折线图。一个轻量的 uPlot 封装：初始时画布尺寸只有
// 1x1，等 DOM 完成布局之后再和容器同步真实尺寸。折线本身和它下方的柔和渐变
// 填充色，会根据这位交易员整体是盈利还是亏损，分别显示为绿色或红色。

import uPlot, { type Options } from "uplot";
import "uplot/dist/uPlot.min.css";

import type { ChartPoint } from "./state";

const MIN_HEIGHT = 120;
const Y_AXIS_WIDTH = 72;

export class PortfolioChart {
  private plot: uPlot;
  private host: HTMLElement;

  constructor(host: HTMLElement) {
    this.host = host;

    const opts: Options = {
      width: 1,
      height: 1,
      pxAlign: false,
      cursor: { show: false },
      legend: { show: false },
      scales: {
        // 只有一个数据点的话，坐标轴会自动扩展到横跨好几年的范围；
        // 在积累到足够多的数据点、能收紧范围之前，先固定展示一个五分钟的窗口
        x: {
          time: true,
          range: (_u, min, max) => (min === max ? [min - 300, max + 30] : [min, max]),
        },
        y: {
          range: (_u, min, max) =>
            min === max
              ? [min - 100, max + 100]
              : [min - (max - min) * 0.1, max + (max - min) * 0.1],
        },
      },
      axes: [
        {
          stroke: () => getVar("--fg-muted") || "#8a93a1",
          grid: { stroke: () => getVar("--grid") || "#232831" },
        },
        {
          stroke: () => getVar("--fg-muted") || "#8a93a1",
          grid: { stroke: () => getVar("--grid") || "#232831" },
          size: Y_AXIS_WIDTH,
          values: (_u, splits) => splits.map(formatCompact),
        },
      ],
      series: [
        {},
        {
          stroke: (u) => trendColor(u),
          fill: (u) => fillGradient(u),
          width: 2,
        },
      ],
    };
    this.plot = new uPlot(opts, [[], []], host);

    // 用两层 requestAnimationFrame 嵌套，等面板的网格布局真正完成之后，再去读取尺寸
    requestAnimationFrame(() => requestAnimationFrame(() => this.syncSize()));
    new ResizeObserver(() => this.syncSize()).observe(this.host);
    // 用户切换浅色/深色主题时，重新读取一次主题相关的颜色变量
    window.addEventListener("themechange", () => this.plot.redraw());
  }

  update(points: ChartPoint[]): void {
    const xs = points.map((p) => p.t);
    const ys = points.map((p) => p.value);
    this.plot.setData([xs, ys]);
  }

  private syncSize(): void {
    const rect = this.host.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    this.plot.setSize({
      width: Math.floor(rect.width),
      height: Math.max(MIN_HEIGHT, Math.floor(rect.height)),
    });
  }
}

function isUp(u: uPlot): boolean {
  const ys = u.data[1] as number[];
  return ys.length > 1 ? ys[ys.length - 1] >= ys[0] : true;
}

function trendColor(u: uPlot): string {
  const up = isUp(u);
  return getVar(up ? "--trend-up" : "--trend-down") || (up ? "#3fbf7f" : "#e05560");
}

function fillGradient(u: uPlot): CanvasGradient {
  const color = trendColor(u);
  const { ctx, bbox } = u;
  const grad = ctx.createLinearGradient(0, bbox.top, 0, bbox.top + bbox.height);
  grad.addColorStop(0, hexToRgba(color, 0.28));
  grad.addColorStop(1, hexToRgba(color, 0));
  return grad;
}

function getVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function hexToRgba(hex: string, alpha: number): string {
  const h = hex.replace("#", "");
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function formatCompact(n: number): string {
  // 账户市值大多在 1 万美元上下，所以在这么窄的区间里需要显示完整数字才能区分开
  if (n >= 1_000_000) return `¥${(n / 1_000_000).toFixed(2)}M`;
  return `¥${Math.round(n).toLocaleString("zh-CN")}`;
}
