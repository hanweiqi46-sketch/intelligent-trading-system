from datetime import datetime, timedelta

import pytest

from backend.accounts import Account
from backend.risk import (
    check_price_limit,
    limit_prices,
    limit_ratio,
    sellable_quantity,
)


def test_position_limit_rejects_oversized_buy(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    with pytest.raises(ValueError, match="仓位"):
        account.buy_shares("000001", 600, "too large")
    refreshed = Account.get("tester")
    assert refreshed.holdings == {}


def test_position_limit_allows_small_buy(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "small")
    refreshed = Account.get("tester")
    assert refreshed.holdings["sz000001"] == 100


def test_t_plus_one_blocks_same_day_sell(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "open")
    with pytest.raises(ValueError, match="T\\+1"):
        account.sell_shares("000001", 100, "same day")
    refreshed = Account.get("tester")
    assert refreshed.holdings["sz000001"] == 100


def test_t_plus_one_allows_next_day_sell(account, quote_factory, monkeypatch):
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

    held.sell_shares("000001", 100, "next day")
    refreshed = Account.get("tester")
    assert refreshed.holdings == {}


def test_limit_up_rejects_buy(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=11.0, prev_close=10.0),
    )
    with pytest.raises(ValueError, match="涨停"):
        account.buy_shares("000001", 100, "limit up")


def test_limit_down_rejects_sell(account, quote_factory, monkeypatch):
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

    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=9.0, prev_close=10.0),
    )
    with pytest.raises(ValueError, match="跌停"):
        held.sell_shares("000001", 100, "limit down")


def test_chinext_uses_twenty_percent_limit():
    assert limit_ratio("300001") == 0.20
    assert limit_ratio("688001") == 0.20
    assert limit_ratio("000001") == 0.10
    assert limit_prices(10.0, 0.10) == (11.0, 9.0)


def test_duplicate_buy_is_rejected(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "first")
    with pytest.raises(ValueError, match="重复下单"):
        account.buy_shares("000001", 100, "retry")
    refreshed = Account.get("tester")
    assert refreshed.holdings["sz000001"] == 100
    assert len(refreshed.transactions) == 1


def test_price_outside_limit_band_is_rejected(quote_factory):
    quote = quote_factory(price=12.0, prev_close=10.0)
    with pytest.raises(ValueError, match="涨跌停"):
        check_price_limit("buy", quote)


def test_sellable_quantity_excludes_today_buys(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "today")
    held = Account.get("tester")
    today = datetime.now().strftime("%Y-%m-%d")
    assert sellable_quantity(held.holdings, held.transactions, "000001", today) == 0
