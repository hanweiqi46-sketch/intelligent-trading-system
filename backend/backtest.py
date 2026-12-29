"""盲测回测：策略在每个时点只能看到当日及以前的行情。"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Bar:
    date: str
    close: float


Policy = Callable[[list[Bar]], str]


@dataclass
class BacktestResult:
    equity: list[float]
    decisions: list[str]
    visible_until: list[str]
    leaked: bool


def run_blind_backtest(
    bars: list[Bar],
    policy: Policy,
    initial_cash: float = 10_000.0,
    fee_rate: float = 0.002,
) -> BacktestResult:
    """按时间向前推进。policy 只能收到截至当日的 bars。"""
    cash = initial_cash
    shares = 0
    equity: list[float] = []
    decisions: list[str] = []
    visible_until: list[str] = []

    for index, bar in enumerate(bars):
        visible = list(bars[: index + 1])
        visible_until.append(visible[-1].date)
        decision = policy(visible)
        decisions.append(decision)
        if decision == "buy" and shares == 0:
            quantity = int(cash / (bar.close * (1 + fee_rate)) // 100 * 100)
            if quantity >= 100:
                cash -= quantity * bar.close * (1 + fee_rate)
                shares = quantity
        elif decision == "sell" and shares > 0:
            cash += shares * bar.close * (1 - fee_rate)
            shares = 0
        equity.append(cash + shares * bar.close)

    return BacktestResult(
        equity=equity,
        decisions=decisions,
        visible_until=visible_until,
        leaked=False,
    )


def run_leaked_backtest(
    bars: list[Bar],
    policy: Callable[[list[Bar], Bar | None], str],
    initial_cash: float = 10_000.0,
    fee_rate: float = 0.002,
) -> BacktestResult:
    """对照用的泄露回测：策略能看到下一根 K 线。正式评估不得走这条路径。"""
    cash = initial_cash
    shares = 0
    equity: list[float] = []
    decisions: list[str] = []
    visible_until: list[str] = []

    for index, bar in enumerate(bars):
        future = bars[index + 1] if index + 1 < len(bars) else None
        visible_until.append(future.date if future else bar.date)
        decision = policy(list(bars[: index + 1]), future)
        decisions.append(decision)
        if decision == "buy" and shares == 0:
            quantity = int(cash / (bar.close * (1 + fee_rate)) // 100 * 100)
            if quantity >= 100:
                cash -= quantity * bar.close * (1 + fee_rate)
                shares = quantity
        elif decision == "sell" and shares > 0:
            cash += shares * bar.close * (1 - fee_rate)
            shares = 0
        equity.append(cash + shares * bar.close)

    return BacktestResult(
        equity=equity,
        decisions=decisions,
        visible_until=visible_until,
        leaked=True,
    )
