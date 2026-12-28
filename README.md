# Intelligent Trading System

基于 MCP 的 A 股模拟交易系统。四位风格不同的虚拟交易员由大模型驱动，通过账户、行情、搜索、网页抓取和记忆等工具做研究、下单，并把过程写进本地数据库。前端仪表盘只负责展示，不直接下单。

这是模拟盘，账户资金和成交都在本地完成，不能用于真实交易决策。

## 系统怎么工作

```
交易大厅  backend.trading_floor
    │  每隔 N 分钟跑一轮
    ▼
四位交易员 agent  ──调用──►  研究员 agent
    │                           │
    │                           ├─ Fetch 抓取网页
    │                           ├─ Tavily 搜索
    │                           └─ 知识图谱记忆
    │
    ├─ accounts_server  账户读写、买卖、改策略
    ├─ market_server    A 股行情
    └─ push_server      推送通知

accounts.db  ◄── 交易大厅写入
     │
     ├── FastAPI  backend.api     只读 JSON
     │       └── Vite 前端         http://127.0.0.1:5173
     └── Gradio 面板 app.py        备用仪表盘
```

四位交易员：

| 名字 | 风格 |
|---|---|
| 守拙 | 价值投资，偏长期持有 |
| 逆势 | 宏观交易，偏逆向 |
| 均衡 | 系统化、分散配置 |
| 锐进 | 追逐创新成长 |

每位交易员初始资金 10,000 元人民币。买入按 100 股整数倍，成交价含 0.2% 点差。行情优先走腾讯接口，失败时回退到本地模拟价格。

## 目录

```
backend/          账户、行情、MCP 服务器、交易员、调度、API
frontend/         Vite + TypeScript 仪表盘
demo/             Gradio 备用面板
memory/           交易员记忆库
accounts.db       账户和日志（运行后生成或更新）
app.py            启动 Gradio 面板
.env              本地密钥和调度开关
```

## 环境要求

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js 和 npx（Tavily、记忆 MCP，以及前端）
- 能访问外网：模型接口、Tavily、腾讯行情、`uvx mcp-server-fetch`

## 配置

在项目根目录编辑 `.env`。至少需要：

```bash
# 模型。全部走 DeepSeek 官方接口，密钥使用 DEEPSEEK_KEY。
DEEPSEEK_KEY=你的密钥

# 研究员搜索
TAVILY_API_KEY=你的密钥

# 可选：交易后推送到手机
PUSHOVER_USER=
PUSHOVER_TOKEN=

# 调度
RUN_EVERY_N_MINUTES=60
RUN_EVEN_WHEN_MARKET_IS_CLOSED=false
USE_MANY_MODELS=false
```

默认四位交易员都使用 `deepseek-flash`。`USE_MANY_MODELS=true` 时，守拙和逆势使用 `deepseek-v4-pro`，均衡和锐进使用 `deepseek-flash`。所有模型都通过 DeepSeek 官方接口调用，密钥读取 `.env` 中的 `DEEPSEEK_KEY`。

默认只在沪深交易时段运行：工作日 9:30–11:30、13:00–15:00（北京时间），并按上交所公布的节假日休市。休市时也要跑，把 `RUN_EVEN_WHEN_MARKET_IS_CLOSED` 设为 `true`。

`.env` 含密钥，不要提交或发给别人。

## 安装

在项目根目录执行：

```bash
uv sync
cd frontend
npm install
cd ..
```

## 启动

推荐在项目根目录执行启动脚本：

```bash
chmod +x start.sh
./start.sh
```

默认启动 API 和前端。需要自动交易时加上 `--trade`；需要 Gradio 备用面板时加上 `--gradio`；全部启动用 `--all`。清空四位交易员账户后再启动，加上 `--reset`。

也可以手动开多个终端，工作目录都在项目根目录。前端在 `frontend/`。

**1. 初始化账户和策略**（第一次，或想清空重来时）

```bash
uv run -m backend.reset
```

如果只是补上空策略、不想清空账户，启动 API 或交易大厅时会自动写入默认策略。

**2. 启动交易大厅**

```bash
uv run -m backend.trading_floor
```

**3. 启动 API**

```bash
uv run uvicorn backend.api:app --port 8000
```

**4. 启动前端**

```bash
cd frontend
npm run dev
```

浏览器打开 [http://127.0.0.1:5173](http://127.0.0.1:5173)。开发模式下，Vite 会把 `/api` 代理到 8000 端口。

如果只想用 Gradio 备用面板，在交易大厅运行的同时执行：

```bash
uv run app.py
```

## 常用操作

重置四位交易员账户和初始策略：

```bash
uv run -m backend.reset
```

单独查看某只股票的模拟/真实行情逻辑在 `backend/market.py`。账户规则在 `backend/accounts.py`。

## 注意

- 数据库固定写在项目根目录的 `accounts.db`，不依赖当前工作目录。
- 前端生产构建 `npm run build` 后，`vite preview` 不会自动代理 `/api`，需要另外处理反向代理。
- 本系统会调用外部模型和搜索接口，产生费用，并受对方限流影响。
