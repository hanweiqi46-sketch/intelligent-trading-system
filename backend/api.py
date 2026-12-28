"""搭在交易大厅之上的 HTTP API，供独立的前端使用。

demo/ 目录下的 Gradio 面板是在同一个进程内直接读取 accounts.db 的。这个 API
把同样的数据以 JSON 形式对外提供，这样一个独立的 Web 前端就能渲染它。这里的
接口全部都是只读的；交易大厅本身是在另一个进程里异步写入数据库的。

    uv run uvicorn backend.api:app --port 8000
"""

from fastapi import FastAPI, HTTPException

from backend import market
from backend.accounts import Account
from backend.database import read_log
from backend.reset import ensure_strategies
from backend.trading_floor import names, lastnames, short_model_names

# 和 demo/ 里的日志颜色保持一致，这样前端能还原出同样的面板配色
LOG_COLORS = {
    "trace": "#87CEEB",
    "agent": "#00dddd",
    "function": "#00dd00",
    "generation": "#dddd00",
    "response": "#aa00dd",
    "account": "#dd0000",
}
DEFAULT_LOG_COLOR = "#87CEEB"

roster = [
    {"name": name, "lastname": lastname, "model_name": model_name}
    for name, lastname, model_name in zip(names, lastnames, short_model_names)
]
roster_by_name = {trader["name"].lower(): trader for trader in roster}

app = FastAPI(title="Intelligent Trading System")
ensure_strategies()


def holdings_detail(account: Account) -> list[dict]:
    """当前持仓，附上价格、市值和未实现盈亏等详细信息。"""
    details = []
    for symbol, quantity in account.holdings.items():
        try:
            price = market.get_share_price(symbol)
        except ValueError:
            price = 0.0
        cost = account.average_cost(symbol)
        details.append(
            {
                "symbol": symbol,
                "quantity": quantity,
                "price": price,
                "avg_cost": cost,
                "market_value": price * quantity,
                "unrealized_pnl": (price - cost) * quantity,
            }
        )
    return details


def require_trader(name: str) -> dict:
    trader = roster_by_name.get(name.lower())
    if not trader:
        raise HTTPException(status_code=404, detail=f"Unknown trader {name}")
    return trader


def load_account(name: str) -> Account:
    try:
        return Account.get(name, create=False)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Account {name} does not exist")


@app.get("/api/traders")
def get_traders() -> list[dict]:
    """交易大厅上的四位交易员。"""
    return roster


@app.get("/api/market")
def get_market() -> dict:
    """当前用的是哪个价格数据来源，以及市场是否处于开盘状态。"""
    market.get_share_price("600519")
    return {"source": market.get_market_source(), "is_market_open": market.is_market_open()}


@app.get("/api/traders/{name}")
def get_trader(name: str) -> dict:
    """某位交易员的完整状态：市值、盈亏、持仓、交易记录和历史走势。"""
    trader = require_trader(name)
    account = load_account(name)
    holdings = holdings_detail(account)
    portfolio_value = account.balance + sum(h["market_value"] for h in holdings)
    return {
        "name": trader["name"],
        "lastname": trader["lastname"],
        "model_name": trader["model_name"],
        "balance": account.balance,
        "strategy": account.strategy,
        "portfolio_value": portfolio_value,
        "pnl": account.calculate_profit_loss(portfolio_value),
        "holdings": holdings,
        "transactions": account.list_transactions(),
        "time_series": [{"datetime": ts, "value": value} for ts, value in account.portfolio_value_time_series],
    }


@app.get("/api/traders/{name}/logs")
def get_trader_logs(name: str, last_n: int = 13) -> list[dict]:
    """最近的追踪日志和账户日志，按时间从早到晚排列，附带对应的面板颜色。"""
    require_trader(name)
    rows = list(read_log(name, last_n))
    return [
        {"datetime": ts, "type": kind, "message": message, "color": LOG_COLORS.get(kind, DEFAULT_LOG_COLOR)}
        for ts, kind, message in rows
    ]
