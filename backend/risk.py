"""确定性风控：即使模型决策错误，也不能提交违规订单。"""

from datetime import datetime

from .market import Quote, normalize_symbol

MAX_SINGLE_POSITION_RATIO = 0.5  # 单票市值不超过当前组合市值的 50%
DUPLICATE_WINDOW_SECONDS = 60
MAIN_BOARD_LIMIT = 0.10
WIDE_LIMIT = 0.20
ST_LIMIT = 0.05


def limit_ratio(symbol: str, name: str = "") -> float:
    """按板块和 ST 标记返回涨跌停幅度。"""
    ticker = normalize_symbol(symbol)
    code = ticker[2:]
    if "ST" in name.upper():
        return ST_LIMIT
    if code.startswith(("300", "301", "688", "689")):
        return WIDE_LIMIT
    return MAIN_BOARD_LIMIT


def limit_prices(prev_close: float, ratio: float) -> tuple[float, float]:
    """返回涨停价和跌停价，价格保留两位小数。"""
    limit_up = round(prev_close * (1 + ratio), 2)
    limit_down = round(prev_close * (1 - ratio), 2)
    return limit_up, limit_down


def check_price_limit(side: str, quote: Quote) -> None:
    """涨停拒绝买入，跌停拒绝卖出；价格越过涨跌停视为坏数据。"""
    ratio = limit_ratio(quote.symbol, quote.name)
    limit_up, limit_down = limit_prices(quote.prev_close, ratio)
    if quote.price > limit_up or quote.price < limit_down:
        raise ValueError(
            f"{quote.symbol} 价格 {quote.price} 超出涨跌停区间 [{limit_down}, {limit_up}]"
        )
    if side == "buy" and quote.price >= limit_up:
        raise ValueError(f"{quote.symbol} 涨停，拒绝买入")
    if side == "sell" and quote.price <= limit_down:
        raise ValueError(f"{quote.symbol} 跌停，拒绝卖出")


def bought_today(transactions, symbol: str, today: str) -> int:
    """统计指定交易日买入的股数，用于 T+1 可卖数量计算。"""
    ticker = normalize_symbol(symbol)
    quantity = 0
    for transaction in transactions:
        try:
            trade_symbol = normalize_symbol(transaction.symbol)
        except ValueError:
            trade_symbol = transaction.symbol
        if trade_symbol != ticker or transaction.quantity <= 0:
            continue
        if transaction.timestamp.startswith(today):
            quantity += transaction.quantity
    return quantity


def sellable_quantity(holdings: dict[str, int], transactions, symbol: str, today: str) -> int:
    """A 股 T+1：当日买入的股份当日不可卖出。"""
    ticker = normalize_symbol(symbol)
    held = holdings.get(ticker, 0)
    return max(0, held - bought_today(transactions, ticker, today))


def check_t_plus_one(holdings, transactions, symbol: str, quantity: int, today: str) -> None:
    available = sellable_quantity(holdings, transactions, symbol, today)
    if quantity > available:
        raise ValueError(
            f"{normalize_symbol(symbol)} 受 T+1 限制，今日可卖 {available} 股，不能卖出 {quantity} 股"
        )


def check_position_limit(
    balance: float,
    holdings: dict[str, int],
    prices: dict[str, float],
    symbol: str,
    quantity: int,
    price: float,
) -> None:
    """买入后单票市值不得超过组合市值的上限。"""
    ticker = normalize_symbol(symbol)
    portfolio_value = balance
    for held_symbol, held_qty in holdings.items():
        portfolio_value += prices.get(held_symbol, 0.0) * held_qty
    if portfolio_value <= 0:
        raise ValueError("组合市值无效，拒绝买入")
    new_position_value = (holdings.get(ticker, 0) + quantity) * price
    if new_position_value / portfolio_value > MAX_SINGLE_POSITION_RATIO:
        raise ValueError(
            f"{ticker} 买入后仓位将超过组合市值的 {int(MAX_SINGLE_POSITION_RATIO * 100)}%"
        )


def order_key(side: str, symbol: str, quantity: int) -> str:
    return f"{side}:{normalize_symbol(symbol)}:{quantity}"


def check_duplicate_order(last_key: str, last_at: str, side: str, symbol: str, quantity: int, now: datetime) -> None:
    """同一账户在短时间内重复提交相同买卖请求时拒绝。"""
    key = order_key(side, symbol, quantity)
    if not last_key or last_key != key or not last_at:
        return
    previous = datetime.strptime(last_at, "%Y-%m-%d %H:%M:%S")
    elapsed = (now - previous).total_seconds()
    if 0 <= elapsed < DUPLICATE_WINDOW_SECONDS:
        raise ValueError(f"重复下单被拒绝: {key}")
