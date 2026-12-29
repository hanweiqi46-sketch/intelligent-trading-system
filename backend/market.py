"""A 股行情：交易使用腾讯实时行情，失败时拒绝下单；展示层可回退到模拟价格。"""

from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import httpx

from .market_simulator import simulated_price


QUOTE_URL = "https://qt.gtimg.cn/q={ticker}"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
# 腾讯返回：0 保留、1 名称、2 代码、3 当前价、4 昨收、5 今开
PRICE_FIELD_INDEX = 3
PREV_CLOSE_FIELD_INDEX = 4
NAME_FIELD_INDEX = 1

# 上交所公布的休市日。周末休市由 weekday 判断，这里只列工作日休市。
MARKET_HOLIDAYS = {
    date(2026, 1, 1),
    date(2026, 1, 2),
    date(2026, 2, 16),
    date(2026, 2, 17),
    date(2026, 2, 18),
    date(2026, 2, 19),
    date(2026, 2, 20),
    date(2026, 2, 23),
    date(2026, 4, 6),
    date(2026, 5, 1),
    date(2026, 5, 4),
    date(2026, 5, 5),
    date(2026, 6, 19),
    date(2026, 9, 25),
    date(2026, 10, 1),
    date(2026, 10, 2),
    date(2026, 10, 5),
    date(2026, 10, 6),
    date(2026, 10, 7),
    date(2027, 1, 1),
    date(2027, 2, 5),
    date(2027, 2, 8),
    date(2027, 2, 9),
    date(2027, 2, 10),
    date(2027, 2, 11),
    date(2027, 2, 12),
    date(2027, 4, 5),
    date(2027, 5, 3),
    date(2027, 5, 4),
    date(2027, 5, 5),
    date(2027, 6, 9),
    date(2027, 9, 15),
    date(2027, 10, 1),
    date(2027, 10, 4),
    date(2027, 10, 5),
    date(2027, 10, 6),
    date(2027, 10, 7),
}

_last_source = "tencent"
_quote_cache: dict[str, "Quote"] = {}


class QuoteError(ValueError):
    """实时行情不可用，交易路径必须拒绝下单。"""


@dataclass(frozen=True)
class Quote:
    symbol: str
    name: str
    price: float
    prev_close: float
    source: str


def normalize_symbol(symbol: str) -> str:
    """标准化沪深股票代码，并补上腾讯行情接口使用的市场前缀。"""
    value = symbol.strip().lower()
    if value.startswith(("sh", "sz")):
        market, code = value[:2], value[2:]
    else:
        code = value
        if code.startswith(("5", "6", "9")):
            market = "sh"
        elif code.startswith(("0", "1", "2", "3")):
            market = "sz"
        else:
            raise ValueError(f"无法识别沪深股票代码: {symbol}")
    if len(code) != 6 or not code.isdigit():
        raise ValueError(f"A 股代码应为 6 位数字: {symbol}")
    return market + code


def parse_tencent_quote(symbol: str, payload: str) -> Quote:
    """从腾讯行情文本中取出名称、现价和昨收。"""
    fields = payload.split("~")
    if len(fields) <= PREV_CLOSE_FIELD_INDEX:
        raise QuoteError("行情接口返回字段不足")
    try:
        price = float(fields[PRICE_FIELD_INDEX])
        prev_close = float(fields[PREV_CLOSE_FIELD_INDEX])
    except ValueError as exc:
        raise QuoteError("行情接口返回了无法解析的价格") from exc
    if price <= 0 or prev_close <= 0:
        raise QuoteError("行情接口没有返回有效价格")
    return Quote(
        symbol=symbol,
        name=fields[NAME_FIELD_INDEX],
        price=price,
        prev_close=prev_close,
        source="tencent",
    )


def parse_tencent_price(payload: str) -> float:
    """从腾讯行情文本中取出当前价。"""
    return parse_tencent_quote("unknown", payload).price


def get_market_source() -> str:
    """返回最近一次询价实际使用的数据来源。"""
    return _last_source


def fetch_live_quote(symbol: str) -> Quote:
    """请求腾讯实时行情。失败时抛出 QuoteError，不返回模拟价格。"""
    ticker = normalize_symbol(symbol)
    try:
        response = httpx.get(QUOTE_URL.format(ticker=ticker), timeout=5.0)
        response.raise_for_status()
        text = response.content.decode("gbk", errors="replace")
        if '="' not in text:
            raise QuoteError("行情接口返回格式无效")
        payload = text.split('="', 1)[1].split('"', 1)[0]
        if not payload:
            raise QuoteError("行情接口没有返回该股票数据")
        return parse_tencent_quote(ticker, payload)
    except QuoteError:
        raise
    except Exception as exc:
        raise QuoteError(f"行情请求失败: {symbol}") from exc


def get_trade_quote(symbol: str) -> Quote:
    """交易专用询价。实时行情失败时拒绝，避免用假价格成交。"""
    global _last_source
    ticker = normalize_symbol(symbol)
    try:
        quote = fetch_live_quote(ticker)
    except Exception as exc:
        raise QuoteError(f"行情不可用，拒绝下单: {symbol}") from exc
    _quote_cache[ticker] = quote
    _last_source = "tencent"
    return quote


def get_share_price(symbol: str) -> float:
    """返回展示用价格。实时行情失败时回退到最近成功报价或模拟价格。"""
    global _last_source
    ticker = normalize_symbol(symbol)
    try:
        return get_trade_quote(ticker).price
    except (QuoteError, ValueError):
        cached = _quote_cache.get(ticker)
        if cached:
            _last_source = cached.source
            return cached.price
        print(f"A-share quote unavailable for {symbol}; using a simulated display price")
        _last_source = "simulated"
        return simulated_price(ticker)


def is_market_open(now: datetime | None = None) -> bool:
    """按北京时间判断沪深交易时段（工作日 9:30–11:30、13:00–15:00，节假日休市）。"""
    current = now.astimezone(SHANGHAI_TZ) if now else datetime.now(SHANGHAI_TZ)
    if current.weekday() >= 5 or current.date() in MARKET_HOLIDAYS:
        return False
    clock = current.time()
    morning = time(9, 30) <= clock <= time(11, 30)
    afternoon = time(13, 0) <= clock <= time(15, 0)
    return morning or afternoon
