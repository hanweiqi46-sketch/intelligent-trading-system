import pytest

from backend.accounts import Account
from backend.database import ensure_schema
from backend.market import Quote


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """每个测试使用独立账户库，避免改写本地模拟盘数据。"""
    db_file = tmp_path / "accounts.db"
    monkeypatch.setenv("ACCOUNTS_DB", str(db_file))
    ensure_schema()
    return db_file


@pytest.fixture
def account(isolated_db):
    trader = Account.get("tester")
    trader.reset("test")
    return trader


@pytest.fixture
def quote_factory():
    def make(symbol="sz000001", price=10.0, prev_close=10.0, name="平安银行"):
        return Quote(
            symbol=symbol,
            name=name,
            price=price,
            prev_close=prev_close,
            source="tencent",
        )

    return make
