// 每位交易员的活动日志。这些行数据从后端拿到时已经按类型上好了颜色
// （和 Gradio 面板用的是同一套自定义追踪配色）。

import type { LogRow } from "./api";

export class LogView {
  private host: HTMLElement;

  constructor(host: HTMLElement) {
    this.host = host;
    host.classList.add("log");
  }

  render(rows: LogRow[]): void {
    this.host.innerHTML = "";
    if (rows.length === 0) {
      const empty = document.createElement("div");
      empty.className = "log-empty";
      empty.textContent = "Waiting for activity";
      this.host.append(empty);
      return;
    }
    for (const row of rows) {
      const el = document.createElement("div");
      el.className = "log-row";

      const time = document.createElement("span");
      time.className = "log-time";
      time.textContent = timeOf(row.datetime);

      const type = document.createElement("span");
      type.className = "log-type";
      type.style.color = row.color;
      type.textContent = row.type;

      const text = document.createElement("span");
      text.className = "log-text";
      text.textContent = row.message;

      el.append(time, type, text);
      this.host.append(el);
    }
    this.host.scrollTop = this.host.scrollHeight;
  }
}

function timeOf(stamp: string): string {
  // 兼容 "YYYY-MM-DD HH:MM:SS" 和 ISO 时间戳，只展示其中的时间部分。
  const normalized = stamp.replace("T", " ");
  const parts = normalized.split(" ");
  return parts.length > 1 ? parts[1].slice(0, 8) : stamp;
}
