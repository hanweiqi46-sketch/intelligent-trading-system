import gradio as gr
from demo.util import Color
import pandas as pd
from backend.trading_floor import names, lastnames, short_model_names
import plotly.express as px
from backend.accounts import Account
from backend.database import read_log

# 不同类型日志对应的显示颜色
mapper = {
    "trace": Color.WHITE,
    "agent": Color.CYAN,
    "function": Color.GREEN,
    "generation": Color.YELLOW,
    "response": Color.MAGENTA,
    "account": Color.RED,
}


class Trader:
    """面板层的“交易员”封装：持有账户数据，并提供各种给 UI 展示用的格式化方法。"""

    def __init__(self, name: str, lastname: str, model_name: str):
        self.name = name
        self.lastname = lastname
        self.model_name = model_name
        self.account = Account.get(name)

    def reload(self):
        """从数据库重新加载最新的账户数据。"""
        self.account = Account.get(self.name)

    def get_title(self) -> str:
        return f"<div style='text-align: center;font-size:34px;'>{self.name}<span style='color:#ccc;font-size:24px;'> ({self.model_name}) - {self.lastname}</span></div>"

    def get_strategy(self) -> str:
        return self.account.get_strategy()

    def get_portfolio_value_df(self) -> pd.DataFrame:
        series = self.account.portfolio_value_time_series
        if not series:
            series = [(pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"), self.account.calculate_portfolio_value())]
        df = pd.DataFrame(series, columns=["datetime", "value"])
        df["datetime"] = pd.to_datetime(df["datetime"])
        return df

    def get_portfolio_value_chart(self):
        """绘制投资组合市值随时间变化的折线图。"""
        df = self.get_portfolio_value_df()
        fig = px.line(df, x="datetime", y="value")
        margin = dict(l=40, r=20, t=20, b=40)
        fig.update_layout(
            height=300,
            margin=margin,
            xaxis_title=None,
            yaxis_title=None,
            paper_bgcolor="#bbb",
            plot_bgcolor="#dde",
        )
        fig.update_xaxes(tickformat="%m/%d", tickangle=45, tickfont=dict(size=8))
        fig.update_yaxes(tickfont=dict(size=8), tickformat=",.0f")
        return fig

    def get_holdings_df(self) -> pd.DataFrame:
        """把持仓数据转换成用于展示的 DataFrame"""
        holdings = self.account.get_holdings()
        if not holdings:
            return pd.DataFrame(columns=["Symbol", "Quantity"])

        df = pd.DataFrame(
            [{"Symbol": symbol, "Quantity": quantity} for symbol, quantity in holdings.items()]
        )
        return df

    def get_transactions_df(self) -> pd.DataFrame:
        """把交易记录转换成用于展示的 DataFrame"""
        transactions = self.account.list_transactions()
        if not transactions:
            return pd.DataFrame(columns=["Timestamp", "Symbol", "Quantity", "Price", "Rationale"])

        return pd.DataFrame(transactions)

    def get_portfolio_value(self) -> str:
        """根据当前价格计算投资组合总价值，并附带盈亏颜色标注"""
        portfolio_value = self.account.calculate_portfolio_value() or 0.0
        pnl = self.account.calculate_profit_loss(portfolio_value) or 0.0
        color = "green" if pnl >= 0 else "red"
        sign = "+" if pnl >= 0 else "-"
        return f"<div style='text-align: center;background-color:{color};'><span style='font-size:32px'>¥{portfolio_value:,.0f}</span><span style='font-size:24px'>&nbsp;&nbsp;&nbsp;{sign}¥{abs(pnl):,.0f}</span></div>"

    def get_logs(self, previous=None) -> str:
        """读取最近的日志，渲染成带颜色的 HTML；如果内容没变化就返回 gr.update()（不触发重渲染）。"""
        logs = read_log(self.name, last_n=13)
        response = ""
        for log in logs:
            timestamp, type, message = log
            color = mapper.get(type, Color.WHITE).value
            response += f"<span style='color:{color}'>{timestamp} : [{type}] {message}</span><br/>"
        response = f"<div style='height:250px; overflow-y:auto;'>{response}</div>"
        if response != previous:
            return response
        return gr.update()


class TraderView:
    """某一位交易员对应的 UI 区块：标题、市值、走势图、日志、持仓表、交易记录表。"""

    def __init__(self, trader: Trader):
        self.trader = trader
        self.portfolio_value = None
        self.strategy = None
        self.chart = None
        self.holdings_table = None
        self.transactions_table = None

    def make_ui(self):
        with gr.Column():
            gr.HTML(self.trader.get_title())
            with gr.Row():
                self.portfolio_value = gr.HTML(self.trader.get_portfolio_value)
            with gr.Row():
                self.strategy = gr.Markdown(self.trader.get_strategy)
            with gr.Row():
                self.chart = gr.Plot(
                    self.trader.get_portfolio_value_chart, container=True, show_label=False
                )
            with gr.Row(variant="panel"):
                self.log = gr.HTML(self.trader.get_logs)
            with gr.Row():
                self.holdings_table = gr.Dataframe(
                    value=self.trader.get_holdings_df,
                    label="Holdings",
                    headers=["Symbol", "Quantity"],
                    row_count=5,
                    column_count=2,
                    max_height=300,
                    elem_classes=["dataframe-fix-small"],
                )
            with gr.Row():
                self.transactions_table = gr.Dataframe(
                    value=self.trader.get_transactions_df,
                    label="Recent Transactions",
                    headers=["Timestamp", "Symbol", "Quantity", "Price", "Rationale"],
                    row_count=5,
                    column_count=5,
                    max_height=300,
                    elem_classes=["dataframe-fix"],
                )

        # 每 120 秒刷新一次市值、走势图、持仓和交易记录（相对较慢的数据）
        timer = gr.Timer(value=120)
        timer.tick(
            fn=self.refresh,
            inputs=[],
            outputs=[
                self.portfolio_value,
                self.strategy,
                self.chart,
                self.holdings_table,
                self.transactions_table,
            ],
            show_progress="hidden",
            queue=False,
        )
        # 每 0.5 秒刷新一次日志（需要更实时展示 agent 的执行过程）
        log_timer = gr.Timer(value=0.5)
        log_timer.tick(
            fn=self.trader.get_logs,
            inputs=[self.log],
            outputs=[self.log],
            show_progress="hidden",
            queue=False,
        )

    def refresh(self):
        """重新加载账户数据，并返回四个输出组件各自的最新值。"""
        self.trader.reload()
        return (
            self.trader.get_portfolio_value(),
            self.trader.get_strategy(),
            self.trader.get_portfolio_value_chart(),
            self.trader.get_holdings_df(),
            self.trader.get_transactions_df(),
        )


# 主界面的构建入口
def create_ui():
    """为交易模拟系统创建主 Gradio 界面"""

    traders = [
        Trader(trader_name, lastname, model_name)
        for trader_name, lastname, model_name in zip(names, lastnames, short_model_names)
    ]
    trader_views = [TraderView(trader) for trader in traders]

    with gr.Blocks(title="Intelligent Trading System", fill_width=True) as ui:
        with gr.Row():
            for trader_view in trader_views:
                trader_view.make_ui()

    return ui
