import pytest

from backend.market import QuoteError, get_trade_quote, parse_tencent_quote
from backend.market_simulator import simulated_price


def test_live_quote_failure_rejects_order(account, monkeypatch):
    def fail(_symbol):
        raise QuoteError("行情不可用，拒绝下单: 000001")

    monkeypatch.setattr("backend.accounts.get_trade_quote", fail)
    before = account.balance

    with pytest.raises(QuoteError, match="拒绝下单"):
        account.buy_shares("000001", 100, "quote failed")

    account = type(account).get("tester")
    assert account.balance == before
    assert account.holdings == {}
    assert account.transactions == []


def test_trade_path_does_not_fill_with_simulated_price(monkeypatch):
    monkeypatch.setattr(
        "backend.market.fetch_live_quote",
        lambda _symbol: (_ for _ in ()).throw(TimeoutError("quote timeout")),
    )
    with pytest.raises(QuoteError, match="拒绝下单"):
        get_trade_quote("000001")


def test_simulated_price_is_not_used_as_trade_fill(account, monkeypatch):
    fake = simulated_price("sz000001")
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: (_ for _ in ()).throw(QuoteError("行情不可用，拒绝下单: 000001")),
    )
    with pytest.raises(QuoteError):
        account.buy_shares("000001", 100, "no fake fill")
    refreshed = type(account).get("tester")
    assert all(tx.price != fake for tx in refreshed.transactions)


def test_bad_quote_payload_is_rejected():
    with pytest.raises(QuoteError):
        parse_tencent_quote("sz000001", "v_sz000001=1~平安银行~000001")
    with pytest.raises(QuoteError):
        parse_tencent_quote("sz000001", "x~平安银行~000001~0~10.0")
    with pytest.raises(QuoteError):
        parse_tencent_quote("sz000001", "x~平安银行~000001~abc~10.0")
