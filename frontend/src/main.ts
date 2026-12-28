// 应用入口：为每位交易员搭建一个面板，然后轮询后端获取投资组合数据和活动日志。
// 交易大厅本身在另一个进程里自主运行；这里只负责读取展示。

import { getMarket, getTrader, getTraderLogs, getTraders } from "./api";
import { TraderPanel } from "./panel";
import { TraderState } from "./state";
import { initTheme } from "./theme";

const DATA_POLL_MS = 6000;
const LOG_POLL_MS = 2000;

initTheme(document.getElementById("btn-theme") as HTMLButtonElement);

const panelHost = document.getElementById("panels")!;
const states = new Map<string, TraderState>();
const panels = new Map<string, TraderPanel>();

async function loadMarket(): Promise<void> {
  // 加载并展示当前的行情数据来源（真实数据 or 模拟数据）以及开盘状态
  try {
    const market = await getMarket();
    const badge = document.getElementById("market-badge")!;
    badge.dataset.source = market.source;
    document.getElementById("market-source")!.textContent =
      market.source === "tencent" ? "A-share quotes" : "Simulated";
    document.getElementById("market-status")!.textContent = market.is_market_open
      ? "Market open"
      : "Market closed";
  } catch (err) {
    console.error("market fetch failed", err);
  }
}

async function buildPanels(): Promise<void> {
  // 拉取交易员名单，为每一位创建对应的状态对象和 UI 面板
  const traders = await getTraders();
  for (const info of traders) {
    const state = new TraderState(info);
    const panel = new TraderPanel(state);
    states.set(info.name, state);
    panels.set(info.name, panel);
    panelHost.append(panel.root);
    panel.mount();
  }
}

async function pollData(): Promise<void> {
  // 并发拉取每位交易员的最新详情，更新各自的面板，然后刷新排行榜和领先标记
  await Promise.all(
    [...states].map(async ([name, state]) => {
      try {
        state.recordDetail(await getTrader(name));
        panels.get(name)!.update();
      } catch (err) {
        console.error(`data fetch failed for ${name}`, err);
      }
    }),
  );
  markLeader();
  renderReturns();
}

function renderReturns(): void {
  // 按收益率从高到低，渲染侧边栏的排行榜列表
  const list = document.getElementById("returns-list")!;
  const rows = [...states.values()]
    .map((s) => s.detail)
    .filter((d): d is NonNullable<typeof d> => d !== null)
    .map((d) => {
      const initial = d.portfolio_value - d.pnl; // 每位交易员的起始本金
      return { name: d.name, pct: initial > 0 ? (d.pnl / initial) * 100 : 0 };
    })
    .sort((a, b) => b.pct - a.pct);
  list.innerHTML = "";
  for (const r of rows) {
    const li = document.createElement("li");
    li.className = "returns-row";
    const name = document.createElement("span");
    name.className = "returns-name";
    name.textContent = r.name;
    const pct = document.createElement("span");
    pct.className = "returns-pct";
    pct.dataset.trend = r.pct >= 0 ? "up" : "down";
    pct.textContent = `${r.pct >= 0 ? "+" : ""}${r.pct.toFixed(1)}%`;
    li.append(name, pct);
    list.append(li);
  }
}

async function pollLogs(): Promise<void> {
  // 并发拉取每位交易员最新的日志行，刷新到各自的面板
  await Promise.all(
    [...panels].map(async ([name, panel]) => {
      try {
        panel.renderLogs(await getTraderLogs(name));
      } catch (err) {
        console.error(`log fetch failed for ${name}`, err);
      }
    }),
  );
}

function markLeader(): void {
  // 找出当前市值最高的交易员，给它的面板打上“领先”标记
  const values = [...states.values()].map((s) => s.detail?.portfolio_value).filter((v): v is number => v !== undefined);
  const best = Math.max(...values);
  // 只有存在唯一一个明确的领先者时才标记；出现并列（比如还没开始交易时）就谁都不标记
  const unique = values.filter((v) => v === best).length === 1;
  for (const [name, state] of states) {
    panels.get(name)!.setLeader(unique && state.detail?.portfolio_value === best);
  }
}

async function main(): Promise<void> {
  await loadMarket();
  await buildPanels();
  await pollData();
  await pollLogs();
  setInterval(pollData, DATA_POLL_MS);
  setInterval(pollLogs, LOG_POLL_MS);
  setInterval(loadMarket, DATA_POLL_MS);
}

main().catch((err) => console.error("startup failed", err));
