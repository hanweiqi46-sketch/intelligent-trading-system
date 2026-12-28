#!/usr/bin/env bash
# 启动 A 股模拟交易系统。默认打开 API 和前端仪表盘。
# 用法：
#   ./start.sh           启动 API + 前端
#   ./start.sh --trade   同时启动交易大厅
#   ./start.sh --gradio  同时启动 Gradio 备用面板
#   ./start.sh --all     启动 API、前端、交易大厅和 Gradio
#   ./start.sh --reset   先重置四位交易员账户，再按默认方式启动

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

START_TRADE=false
START_GRADIO=false
DO_RESET=false

for arg in "$@"; do
  case "$arg" in
    --trade) START_TRADE=true ;;
    --gradio) START_GRADIO=true ;;
    --all)
      START_TRADE=true
      START_GRADIO=true
      ;;
    --reset) DO_RESET=true ;;
    -h|--help)
      sed -n '2,9p' "$0"
      exit 0
      ;;
    *)
      echo "未知参数: $arg"
      echo "使用 ./start.sh --help 查看用法"
      exit 1
      ;;
  esac
done

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "找不到命令: $1"
    exit 1
  fi
}

port_pid() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | head -n 1 || true
}

need_cmd uv
need_cmd npm
need_cmd lsof

if [[ ! -f .env ]]; then
  echo "缺少 .env，请先在项目根目录配置密钥和调度开关。"
  exit 1
fi

if [[ ! -d .venv ]]; then
  echo "正在同步 Python 依赖..."
  uv sync
fi

if [[ ! -d frontend/node_modules ]]; then
  echo "正在安装前端依赖..."
  (cd frontend && npm install)
fi

if [[ "$DO_RESET" == true ]]; then
  echo "正在重置四位交易员账户和策略..."
  uv run -m backend.reset
fi

RUN_DIR="$ROOT/.run"
mkdir -p "$RUN_DIR"
PIDS=()

cleanup() {
  local pid
  for pid in "${PIDS[@]:-}"; do
    if kill -0 "$pid" >/dev/null 2>&1; then
      kill "$pid" >/dev/null 2>&1 || true
    fi
  done
}

trap cleanup EXIT INT TERM

start_if_free() {
  local port="$1"
  local name="$2"
  local logfile="$3"
  shift 3
  local existing
  existing="$(port_pid "$port")"
  if [[ -n "$existing" ]]; then
    echo "$name 已在端口 $port 运行 (pid $existing)，跳过启动。"
    return
  fi
  echo "启动 $name ..."
  "$@" >"$logfile" 2>&1 &
  PIDS+=("$!")
}

start_if_free 8000 "API" "$RUN_DIR/api.log" \
  uv run uvicorn backend.api:app --host 127.0.0.1 --port 8000

start_if_free 5173 "前端" "$RUN_DIR/frontend.log" \
  bash -lc "cd \"$ROOT/frontend\" && npm run dev -- --host 127.0.0.1 --port 5173"

if [[ "$START_TRADE" == true ]]; then
  echo "启动交易大厅 ..."
  uv run -m backend.trading_floor >"$RUN_DIR/trading_floor.log" 2>&1 &
  PIDS+=("$!")
fi

if [[ "$START_GRADIO" == true ]]; then
  start_if_free 7860 "Gradio" "$RUN_DIR/gradio.log" \
    uv run app.py
fi

sleep 1

echo
echo "仪表盘:  http://127.0.0.1:5173"
echo "API:     http://127.0.0.1:8000"
if [[ "$START_GRADIO" == true ]]; then
  echo "Gradio:  http://127.0.0.1:7860"
fi
if [[ "$START_TRADE" == true ]]; then
  echo "交易大厅已启动。默认只在 A 股交易时段运行。"
else
  echo "交易大厅未启动。需要自动交易时执行: ./start.sh --trade"
fi
echo "日志目录: $RUN_DIR"
echo "按 Ctrl+C 停止本次脚本拉起的进程。"
echo

if [[ ${#PIDS[@]} -eq 0 ]]; then
  echo "没有新进程需要看守，脚本结束。"
  trap - EXIT
  exit 0
fi

wait
