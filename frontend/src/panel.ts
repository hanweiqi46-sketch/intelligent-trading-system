// 单个交易员的展示区块：包含市值和盈亏的头部、走势图、热力图、日志。

import type { LogRow } from "./api";
import { PortfolioChart } from "./chart";
import { Heatmap } from "./heatmap";
import { LogView } from "./log";
import type { TraderState } from "./state";
import { TransactionsView } from "./transactions";

export class TraderPanel {
  readonly root: HTMLElement;
  private state: TraderState;
  private chart: PortfolioChart | null = null;
  private heatmap: Heatmap;
  private log: LogView;
  private transactions: TransactionsView;
  private valueEl: HTMLElement;
  private pnlEl: HTMLElement;
  private strategyEl: HTMLElement;

  constructor(state: TraderState) {
    this.state = state;
    const { name, model_name, lastname } = state.info;
    this.root = document.createElement("section");
    this.root.className = "panel";
    this.root.innerHTML = `
      <header class="panel-head">
        <span class="panel-name"></span>
        <span class="panel-sub"></span>
        <span class="panel-value" data-trend="flat">¥0</span>
        <span class="panel-pnl"></span>
        <span class="panel-strategy"></span>
      </header>
      <div class="panel-chart"></div>
      <div class="panel-heatmap"></div>
      <div class="panel-bottom">
        <div class="panel-col">
          <span class="panel-col-label">Activity</span>
          <div class="panel-log"></div>
        </div>
        <div class="panel-col">
          <span class="panel-col-label">Recent trades</span>
          <div class="panel-transactions"></div>
        </div>
      </div>
    `;
    this.root.querySelector(".panel-name")!.textContent = name;
    this.root.querySelector(".panel-sub")!.textContent = `${model_name} · ${lastname}`;
    this.valueEl = this.root.querySelector(".panel-value")!;
    this.pnlEl = this.root.querySelector(".panel-pnl")!;
    this.strategyEl = this.root.querySelector(".panel-strategy")!;
    this.heatmap = new Heatmap(this.root.querySelector(".panel-heatmap")!);
    this.log = new LogView(this.root.querySelector(".panel-log")!);
    this.transactions = new TransactionsView(this.root.querySelector(".panel-transactions")!);
    // 图表要等面板真正挂载到 DOM 之后，在 mount() 里才创建，因为 uPlot 在
    // 构造时如果所在容器还没完成布局，就会出现异常行为。
  }

  mount(): void {
    if (this.chart) return;
    this.chart = new PortfolioChart(this.root.querySelector(".panel-chart") as HTMLElement);
  }

  update(): void {
    const detail = this.state.detail;
    if (detail) {
      const trend = detail.pnl >= 0 ? "up" : "down";
      this.valueEl.textContent = formatMoney(detail.portfolio_value);
      this.valueEl.dataset.trend = trend;
      this.pnlEl.dataset.trend = trend;
      this.pnlEl.textContent = formatPnl(detail.pnl);
      this.heatmap.render(detail.holdings, this.state.priceDirections());
      this.state.rememberPrices();
      const strategy = detail.strategy.trim();
      this.strategyEl.textContent = strategy || "No strategy set yet";
      this.strategyEl.title = strategy;
      this.strategyEl.classList.toggle("empty", !strategy);
      this.transactions.render(detail.transactions);
    }
    this.chart?.update(this.state.chart);
  }

  renderLogs(rows: LogRow[]): void {
    this.log.render(rows);
  }

  setLeader(isLeader: boolean): void {
    if (isLeader) this.root.dataset.leader = "true";
    else delete this.root.dataset.leader;
  }
}

function formatMoney(n: number): string {
  return n.toLocaleString("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: 0 });
}

function formatPnl(n: number): string {
  const sign = n >= 0 ? "+" : "-";
  return `${sign}${Math.abs(n).toLocaleString("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: 0 })}`;
}
