import httpx
import pytest

from backend.accounts import Account
from backend.market import QuoteError, fetch_live_quote, parse_tencent_quote


class FakeResponse:
    def __init__(self, payload: bytes, status_code: int = 200):
        self.content = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "bad status",
                request=httpx.Request("GET", "https://qt.gtimg.cn"),
                response=httpx.Response(self.status_code),
            )


def test_quote_timeout_rejects_buy(account, monkeypatch):
    def timeout(*_args, **_kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("backend.market.httpx.get", timeout)
    before = account.balance
    with pytest.raises(QuoteError, match="拒绝下单"):
        account.buy_shares("000001", 100, "timeout")
    refreshed = Account.get("tester")
    assert refreshed.balance == before
    assert refreshed.transactions == []


def test_malformed_quote_rejects_buy(account, monkeypatch):
    monkeypatch.setattr(
        "backend.market.httpx.get",
        lambda *_args, **_kwargs: FakeResponse(b'v_sz000001="broken";'),
    )
    with pytest.raises(QuoteError):
        account.buy_shares("000001", 100, "bad payload")
    assert Account.get("tester").holdings == {}


def test_empty_quote_payload_is_bad_data(monkeypatch):
    monkeypatch.setattr(
        "backend.market.httpx.get",
        lambda *_args, **_kwargs: FakeResponse('v_sz000001="";'.encode("gbk")),
    )
    with pytest.raises(QuoteError):
        fetch_live_quote("000001")


def test_duplicate_request_does_not_double_fill(account, quote_factory, monkeypatch):
    monkeypatch.setattr(
        "backend.accounts.get_trade_quote",
        lambda _symbol: quote_factory(price=10.0, prev_close=10.0),
    )
    account.buy_shares("000001", 100, "once")
    with pytest.raises(ValueError, match="重复下单"):
        account.buy_shares("000001", 100, "once")
    refreshed = Account.get("tester")
    assert len(refreshed.transactions) == 1
    assert refreshed.holdings["sz000001"] == 100


def test_http_error_is_treated_as_quote_failure(monkeypatch):
    monkeypatch.setattr(
        "backend.market.httpx.get",
        lambda *_args, **_kwargs: FakeResponse(b"", status_code=503),
    )
    with pytest.raises(QuoteError):
        fetch_live_quote("000001")


def test_parse_rejects_non_numeric_previous_close():
    with pytest.raises(QuoteError):
        parse_tencent_quote("sz000001", "x~平安银行~000001~10.0~n/a")
