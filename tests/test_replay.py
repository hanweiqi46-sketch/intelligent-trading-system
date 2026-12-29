from datetime import datetime, timedelta

from backend.accounts import Account
from backend.market import QuoteError
from backend.replay import TrajectoryStep, assert_trajectory, replay_orders


def test_replay_rejects_illegal_agent_actions(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    steps = [
        TrajectoryStep("buy", "000001", 100, "open"),
        TrajectoryStep("buy", "000001", 100, "duplicate"),
        TrajectoryStep("sell", "000001", 100, "same day"),
        TrajectoryStep("buy", "000001", 600, "oversized"),
    ]
    trajectory = replay_orders(account, steps)
    assert_trajectory(trajectory, [True, False, False, False])
    refreshed = Account.get("tester")
    assert refreshed.holdings["sz000001"] == 100
    assert len(refreshed.transactions) == 1


def test_replay_records_quote_failure_without_fill(account, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: (_ for _ in ()).throw(QuoteError("行情不可用，拒绝下单: 000001")),
    )
    trajectory = replay_orders(
        account,
        [TrajectoryStep("buy", "000001", 100, "no quote")],
    )
    assert_trajectory(trajectory, [False])
    assert Account.get("tester").transactions == []


def test_replay_allows_next_day_exit(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "open")
    held = Account.get("tester")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    held.transactions[0].timestamp = yesterday
    held.last_order_at = yesterday
    held.save()

    trajectory = replay_orders(held, [TrajectoryStep("sell", "000001", 100, "exit")])
    assert_trajectory(trajectory, [True])
    assert Account.get("tester").holdings == {}
