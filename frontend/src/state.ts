// 每位交易员各自的客户端状态。图表直接使用后端保存的市值时间序列，
// 并在末尾补上当前市值，这样刷新页面后曲线仍然和数据库一致。

import type { Holding, TraderDetail, TraderInfo } from "./api";

export const CHART_MAX_POINTS = 5000;

export interface ChartPoint {
  t: number; // unix 秒级时间戳
  value: number;
}

function toUnixSeconds(stamp: string): number {
  // 存储的时间戳格式是本地时间 "YYYY-MM-DD HH:MM:SS"。
  return new Date(stamp.replace(" ", "T")).getTime() / 1000;
}

export class TraderState {
  readonly info: TraderInfo;
  detail: TraderDetail | null = null;
  chart: ChartPoint[] = [];
  previousPrices: Record<string, number> = {};

  constructor(info: TraderInfo) {
    this.info = info;
  }

  recordDetail(detail: TraderDetail): void {
    this.detail = detail;
    this.chart = detail.time_series.map((p) => ({ t: toUnixSeconds(p.datetime), value: p.value }));
    const now = Date.now() / 1000;
    const last = this.chart[this.chart.length - 1];
    if (!last || last.value !== detail.portfolio_value) {
      this.chart.push({ t: now, value: detail.portfolio_value });
    }
    if (this.chart.length === 0) {
      this.chart = [{ t: now, value: detail.portfolio_value }];
    }
    if (this.chart.length > CHART_MAX_POINTS) {
      this.chart.splice(0, this.chart.length - CHART_MAX_POINTS);
    }
  }

  priceDirections(): Record<string, "up" | "down" | "same"> {
    // 对比这一轮和上一轮的价格，判断每只持仓股票是涨、跌还是不变，
    // 用于在热力图上触发闪烁提示
    const out: Record<string, "up" | "down" | "same"> = {};
    if (!this.detail) return out;
    for (const h of this.detail.holdings) {
      const prev = this.previousPrices[h.symbol];
      out[h.symbol] =
        prev === undefined || prev === h.price ? "same" : h.price > prev ? "up" : "down";
    }
    return out;
  }

  rememberPrices(): void {
    // 记住这一轮的价格，供下一轮对比涨跌方向使用
    if (!this.detail) return;
    this.previousPrices = Object.fromEntries(this.detail.holdings.map((h: Holding) => [h.symbol, h.price]));
  }
}
