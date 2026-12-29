from datetime import datetime
import json

from dotenv import load_dotenv
from pydantic import BaseModel

from .database import read_account, write_account, write_log
from .market import QuoteError, get_share_price, get_trade_quote, normalize_symbol
from .risk import (
    check_duplicate_order,
    check_position_limit,
    check_price_limit,
    check_t_plus_one,
    order_key,
)

load_dotenv(override=True)

INITIAL_BALANCE = 10_000.0  # 每个账户的初始现金余额
SPREAD = 0.002  # 买卖价差：买入时加价、卖出时减价的比例，模拟真实市场的点差
LOT_SIZE = 100  # A 股一手 100 股


class Transaction(BaseModel):
    symbol: str
    quantity: int
    price: float
    timestamp: str
    rationale: str

    def total(self) -> float:
        return self.quantity * self.price

    def __repr__(self):
        return f"{abs(self.quantity)} shares of {self.symbol} at {self.price} each."


class Account(BaseModel):
    name: str
    balance: float
    strategy: str
    holdings: dict[str, int]
    transactions: list[Transaction]
    portfolio_value_time_series: list[tuple[str, float]]
    last_order_key: str = ""
    last_order_at: str = ""

    @classmethod
    def get(cls, name: str, create: bool = True):
        """从数据库读取账户。create=True 时，账户不存在就新建一个初始账户。"""
        fields = read_account(name.lower())
        if not fields:
            if not create:
                raise KeyError(f"Account {name} does not exist")
            fields = {
                "name": name.lower(),
                "balance": INITIAL_BALANCE,
                "strategy": "",
                "holdings": {},
                "transactions": [],
                "portfolio_value_time_series": [],
                "last_order_key": "",
                "last_order_at": "",
            }
            write_account(name, fields)
        account = cls(**fields)
        account._normalize_holdings()
        return account

    def _normalize_holdings(self) -> None:
        """把持仓代码统一成 sh/sz 前缀，避免同一只股票被记成两个代码。"""
        normalized: dict[str, int] = {}
        changed = False
        for symbol, quantity in self.holdings.items():
            try:
                key = normalize_symbol(symbol)
            except ValueError:
                key = symbol
            if key != symbol:
                changed = True
            normalized[key] = normalized.get(key, 0) + quantity
        if changed:
            self.holdings = normalized
            self.save()

    def save(self):
        write_account(self.name.lower(), self.model_dump())

    def reset(self, strategy: str = ""):
        """把账户重置回初始状态，并赋予（或更换）一套投资策略。"""
        self.balance = INITIAL_BALANCE
        self.strategy = strategy
        self.holdings = {}
        self.transactions = []
        self.portfolio_value_time_series = []
        self.last_order_key = ""
        self.last_order_at = ""
        self.save()

    def deposit(self, amount: float):
        """向账户存入资金。"""
        if amount <= 0:
            raise ValueError("Deposit amount must be positive.")
        self.balance += amount
        print(f"Deposited ¥{amount}. New balance: ¥{self.balance}")
        self.save()

    def withdraw(self, amount: float):
        """从账户取出资金，确保余额不会变成负数。"""
        if amount > self.balance:
            raise ValueError("Insufficient funds for withdrawal.")
        self.balance -= amount
        print(f"Withdrew ¥{amount}. New balance: ¥{self.balance}")
        self.save()

    def _canonical_symbol(self, symbol: str) -> str:
        return normalize_symbol(symbol)

    def _record_snapshot(self) -> float:
        portfolio_value = self.calculate_portfolio_value()
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.portfolio_value_time_series.append((stamp, portfolio_value))
        return portfolio_value

    def _holding_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        for symbol in self.holdings:
            try:
                prices[symbol] = get_trade_quote(symbol).price
            except (QuoteError, ValueError):
                prices[symbol] = get_share_price(symbol)
        return prices

    def buy_shares(self, symbol: str, quantity: int, rationale: str) -> str:
        """在资金充足且通过风控的情况下买入股票。"""
        if quantity <= 0 or quantity % LOT_SIZE != 0:
            raise ValueError("A 股买入数量必须是正数，且为 100 股的整数倍。")
        ticker = self._canonical_symbol(symbol)
        now = datetime.now()
        check_duplicate_order(self.last_order_key, self.last_order_at, "buy", ticker, quantity, now)
        quote = get_trade_quote(ticker)
        check_price_limit("buy", quote)
        buy_price = quote.price * (1 + SPREAD)
        total_cost = buy_price * quantity

        if total_cost > self.balance:
            raise ValueError("Insufficient funds to buy shares.")

        prices = self._holding_prices()
        prices[ticker] = quote.price
        check_position_limit(self.balance, self.holdings, prices, ticker, quantity, quote.price)

        self.holdings[ticker] = self.holdings.get(ticker, 0) + quantity
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        transaction = Transaction(
            symbol=ticker,
            quantity=quantity,
            price=buy_price,
            timestamp=timestamp,
            rationale=rationale,
        )
        self.transactions.append(transaction)
        self.balance -= total_cost
        self.last_order_key = order_key("buy", ticker, quantity)
        self.last_order_at = timestamp
        self._record_snapshot()
        self.save()
        write_log(self.name, "account", f"Bought {quantity} of {ticker}")
        return "Completed. Latest details:\n" + self.report()

    def sell_shares(self, symbol: str, quantity: int, rationale: str) -> str:
        """在持有足够股份的情况下卖出股票。卖出须为 100 股整数倍，清仓剩余零股除外。"""
        ticker = self._canonical_symbol(symbol)
        held = self.holdings.get(ticker, 0)
        if quantity <= 0:
            raise ValueError("卖出数量必须是正数。")
        if held < quantity:
            raise ValueError(f"Cannot sell {quantity} shares of {ticker}. Not enough shares held.")
        if quantity != held and quantity % LOT_SIZE != 0:
            raise ValueError("A 股卖出数量必须是 100 股的整数倍，清仓剩余股份除外。")

        now = datetime.now()
        check_duplicate_order(self.last_order_key, self.last_order_at, "sell", ticker, quantity, now)
        check_t_plus_one(
            self.holdings,
            self.transactions,
            ticker,
            quantity,
            now.strftime("%Y-%m-%d"),
        )
        quote = get_trade_quote(ticker)
        check_price_limit("sell", quote)
        sell_price = quote.price * (1 - SPREAD)
        total_proceeds = sell_price * quantity

        self.holdings[ticker] -= quantity
        if self.holdings[ticker] == 0:
            del self.holdings[ticker]
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        transaction = Transaction(
            symbol=ticker,
            quantity=-quantity,
            price=sell_price,
            timestamp=timestamp,
            rationale=rationale,
        )
        self.transactions.append(transaction)
        self.balance += total_proceeds
        self.last_order_key = order_key("sell", ticker, quantity)
        self.last_order_at = timestamp
        self._record_snapshot()
        self.save()
        write_log(self.name, "account", f"Sold {quantity} of {ticker}")
        return "Completed. Latest details:\n" + self.report()

    def calculate_portfolio_value(self):
        """计算这个账户投资组合的总价值。"""
        total_value = self.balance
        for symbol, quantity in self.holdings.items():
            try:
                total_value += get_share_price(symbol) * quantity
            except ValueError:
                continue
        return total_value

    def calculate_profit_loss(self, portfolio_value: float):
        """相对于初始资金，计算盈利或亏损。"""
        return portfolio_value - INITIAL_BALANCE

    def average_cost(self, symbol: str) -> float:
        """按平均成本法计算当前持仓成本；清仓后重新买入只统计本轮持仓。"""
        try:
            ticker = normalize_symbol(symbol)
        except ValueError:
            ticker = symbol
        quantity = 0
        cost = 0.0
        for transaction in self.transactions:
            try:
                trade_symbol = normalize_symbol(transaction.symbol)
            except ValueError:
                trade_symbol = transaction.symbol
            if trade_symbol != ticker:
                continue
            if transaction.quantity > 0:
                cost += transaction.price * transaction.quantity
                quantity += transaction.quantity
            else:
                sell_qty = -transaction.quantity
                if quantity <= 0:
                    continue
                avg = cost / quantity
                cost -= avg * sell_qty
                quantity -= sell_qty
                if quantity <= 0:
                    quantity = 0
                    cost = 0.0
        return cost / quantity if quantity else 0.0

    def get_holdings(self):
        """汇报当前的持仓情况。"""
        return self.holdings

    def get_profit_loss(self):
        """汇报当前这一刻的盈亏情况。"""
        return self.calculate_profit_loss(self.calculate_portfolio_value())

    def list_transactions(self):
        """列出该账户的全部交易记录。"""
        return [transaction.model_dump() for transaction in self.transactions]

    def report(self) -> str:
        """返回一个描述整个账户状态的 JSON 字符串，不改写历史曲线。"""
        portfolio_value = self.calculate_portfolio_value()
        pnl = self.calculate_profit_loss(portfolio_value)
        data = self.model_dump()
        data["total_portfolio_value"] = portfolio_value
        data["total_profit_loss"] = pnl
        write_log(self.name, "account", "Retrieved account details")
        return json.dumps(data)

    def get_strategy(self) -> str:
        """返回这个账户当前的投资策略。"""
        write_log(self.name, "account", "Retrieved strategy")
        return self.strategy

    def change_strategy(self, strategy: str) -> str:
        """如果你（agent）觉得有必要，可以自行决定调用这个方法来更新未来的投资策略。"""
        self.strategy = strategy
        self.save()
        write_log(self.name, "account", "Changed strategy")
        return "Changed strategy"
