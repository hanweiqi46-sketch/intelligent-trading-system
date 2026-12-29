# 自主交易员：多 Agent + MCP 智能交易系统

面向 A 股的多 Agent 模拟交易系统。系统由交易大厅统一调度四位策略不同的交易员 Agent。每位交易员调用研究员 Agent，通过 MCP 接入账户、行情、新闻、网页抓取和独立记忆，完成研究、下单与再平衡。账户、成交和执行链路写入本地 SQLite，由 FastAPI 与 Vite 仪表盘只读展示。

本系统为模拟盘。资金、持仓和成交均在本地完成，不连接券商，不构成投资建议。

## 运行效果

下图为 Vite 仪表盘在交易时段的实盘观测界面。左侧显示开市状态、A 股行情来源和四位交易员的收益排行；右侧按交易员展示组合市值、策略说明、市值曲线、持仓和近期成交。活动日志来自执行链路，界面只读，不能直接下单。

![仪表盘运行截图](docs/dashboard.png)

## 系统架构

```text
交易大厅  backend.trading_floor
    │  按交易时段定时调度
    ▼
四位交易员 Agent
    │
    ├── 研究员 Agent（作为工具调用）
    │     ├── Fetch        抓取网页
    │     ├── Tavily       财经搜索
    │     └── Memory       独立知识图谱
    │
    ├── accounts_server    账户、买卖、策略
    ├── market_server      A 股行情
    └── push_server        交易通知

accounts.db
    ├── FastAPI  backend.api          只读接口
    │     └── Vite 前端                http://127.0.0.1:5173
    └── Gradio 面板  app.py           备用观测面板
```

交易与展示分离。交易大厅负责写入账户和日志，API 与前端只读取结果，仪表盘不能直接下单。

## 交易员

| 交易员 | 风格 | 决策重点 |
|---|---|---|
| 守拙 | 价值 | 基本面、现金流与长期持有 |
| 逆势 | 宏观 | 事件驱动与逆向定价 |
| 均衡 | 系统 | 行业分散与风险平衡 |
| 锐进 | 成长 | 产业变化与高波动机会 |

每位交易员初始资金为 10,000 元人民币，并持有独立策略文本。一轮运行中，交易员先读取账户和策略，再调用研究员获取外部信息，最后通过账户工具执行买卖或调整策略。相邻轮次在“寻找新机会”和“检视现有持仓”之间交替。

研究员不直接管理资金。搜索工具限定为 `tavily_search`，记忆库按交易员分库存放，避免研究结论互相覆盖。

## 运行控制

交易大厅使用 `asyncio` 并发调度四位交易员。调度间隔由 `RUN_EVERY_N_MINUTES` 控制，默认 60 分钟。

默认只在沪深交易时段执行：北京时间工作日 9:30–11:30、13:00–15:00，并按已配置的休市日跳过。将 `RUN_EVEN_WHEN_MARKET_IS_CLOSED` 设为 `true` 后，休市期间也会执行。

单轮控制包括：

- 工具调用循环上限为 30 轮。
- 每个 MCP 会话超时时间为 120 秒。
- 使用 `AsyncExitStack` 统一打开和关闭账户、行情、搜索、记忆等子进程。
- 单个交易员失败时记录异常并结束本轮，不中断其他交易员和后续调度。
- 只有本轮成功结束后，才切换到下一种交易模式。

模型使用另一台电脑上通过 Ollama 提供的本地 `qwen2.5:7b`。接口地址和模型名由 `TAILSCALE_SERVER_URL`、`TAILSCALE_SERVER_MODEL` 配置。四位交易员和研究员共用这一模型。

## 交易规则与存储

账户规则：

- 买入数量必须为 100 股的整数倍。
- 卖出按 100 股整数倍执行，清仓剩余零股除外。
- 成交价包含 0.2% 点差：买入上浮，卖出下浮。
- 股票代码统一为沪深前缀，避免同一标的被记成两条持仓。
- 盈亏按当前组合市值相对初始资金计算。
- 实时行情失败时拒绝下单，不用模拟价格成交。
- 单票买入后市值不超过组合市值的 50%。
- 当日买入的股份当日不可卖出。
- 涨停拒绝买入，跌停拒绝卖出。
- 同一账户在 60 秒内重复提交相同买卖请求时拒绝成交。

交易询价只使用腾讯实时行情。仪表盘展示在行情失败时可回退到最近成功报价或模拟价格，并标明数据来源。

持久化分为两部分：

- `accounts.db`：SQLite，保存账户和运行日志。连接启用 WAL，降低并发读写冲突。
- `memory/<交易员>.db`：LibSQL，保存该交易员的知识图谱记忆。

## 可观测性

系统接入 OpenAI Agents SDK 的 Trace 与 Span。自定义处理器按交易员拆分执行链路，将模型调用、工具调用和账户操作写入日志表。

Vite 仪表盘展示：

- 组合市值、盈亏和收益排行
- 持仓与近期成交
- 市值时间序列
- 按交易员过滤的活动日志
- 行情来源和开闭市状态

界面实例如上文「运行效果」所示。Gradio 面板读取同一数据库，作为备用观测入口。

## 技术栈

| 层次 | 技术 |
|---|---|
| Agent 编排 | Python 3.12、OpenAI Agents SDK、asyncio |
| 模型 | 本地 Qwen2.5 7B，Ollama OpenAI 兼容接口 |
| 工具协议 | MCP |
| 外部工具 | Tavily、Fetch、LibSQL Memory、Pushover |
| 存储 | SQLite、LibSQL |
| 接口 | FastAPI |
| 界面 | Vite、TypeScript、Gradio |

## 目录

```text
backend/          账户、行情、风控、MCP 服务、交易员、调度与 API
frontend/         Vite + TypeScript 仪表盘
demo/             Gradio 备用面板
tests/            风控、故障、轨迹回放和盲测回测
memory/           各交易员的独立记忆库
accounts.db       账户与日志，运行后生成
app.py            Gradio 启动入口
start.sh          本地启动脚本
.env              密钥与调度配置，不纳入版本库
```

主要模块：

| 模块 | 职责 |
|---|---|
| `backend/trading_floor.py` | 定时调度与并发执行 |
| `backend/traders.py` | 交易员、研究员与模型路由 |
| `backend/mcp_servers.py` | MCP 服务装配与生命周期参数 |
| `backend/accounts.py` | 资金、持仓、成交和盈亏 |
| `backend/market.py` | 行情获取与交易时段判断 |
| `backend/database.py` | SQLite 读写 |
| `backend/tracers.py` | Trace、Span 落库 |
| `backend/api.py` | 只读查询接口 |

## 环境要求

- Python 3.12 及以上
- [uv](https://docs.astral.sh/uv/)
- Node.js 与 npx
- 可访问本地 Ollama 模型服务、Tavily、腾讯行情和 `uvx mcp-server-fetch`

## 安装与启动

安装依赖：

```bash
uv sync
cd frontend
npm install
cd ..
```

启动 API 与仪表盘：

```bash
chmod +x start.sh
./start.sh
```

同时启动自动交易：

```bash
./start.sh --trade
```

其他启动方式：

```bash
./start.sh --gradio    # 额外启动 Gradio
./start.sh --all       # API、前端、交易大厅和 Gradio
./start.sh --reset     # 重置四位交易员后再启动
```

浏览器访问 [http://127.0.0.1:5173](http://127.0.0.1:5173)。开发模式下，前端将 `/api` 代理到 `http://127.0.0.1:8000`。

也可以分别启动：

```bash
uv run -m backend.reset
uv run -m backend.trading_floor
uv run uvicorn backend.api:app --host 127.0.0.1 --port 8000
cd frontend && npm run dev
uv run app.py
```

`backend.reset` 会清空四位交易员的账户并写回初始策略。只补齐空策略、不重置资金时，启动 API 或交易大厅即可。

## 测试

```bash
uv run pytest
```

测试覆盖行情失败拒单、仓位上限、T+1、涨跌停、重复下单、超时和坏数据，以及轨迹回放和盲测回测。回测在每个时点只向策略提供当日及以前的行情。

## 只读接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/traders` | 交易员名单、风格与模型 |
| GET | `/api/market` | 行情来源与开闭市状态 |
| GET | `/api/traders/{name}` | 资金、持仓、成交、盈亏与市值序列 |
| GET | `/api/traders/{name}/logs` | 最近的执行日志 |

## 范围说明

- 成交发生在本地账户中，系统不提交真实委托。
- 数据库路径固定为项目根目录，不依赖当前工作目录。
- 外部模型和搜索调用会产生费用，并受服务商限流影响。
- 前端生产构建后的静态预览不会自动代理 `/api`，部署时需要单独配置反向代理。
