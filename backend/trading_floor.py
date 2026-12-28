"""
trading_floor.py 交易大厅：启动入口，定时调度4个交易员
"""
from .traders import Trader
from .reset import ensure_strategies
from typing import List
import asyncio
import time
from .tracers import LogTracer
from agents import add_trace_processor
from .market import is_market_open
from dotenv import load_dotenv
import os

load_dotenv(override=True)
# 三个环境变量开关
    #每隔多少分钟跑一轮
RUN_EVERY_N_MINUTES = int(os.getenv("RUN_EVERY_N_MINUTES", "60"))
    #休市时是否也跑
RUN_EVEN_WHEN_MARKET_IS_CLOSED = (
    os.getenv("RUN_EVEN_WHEN_MARKET_IS_CLOSED", "false").strip().lower() == "true"
)
    #四人是否分别使用 DeepSeek 的不同模型
USE_MANY_MODELS = os.getenv("USE_MANY_MODELS", "false").strip().lower() == "true"


# 四位虚拟交易员的名字和风格标签
names = ["守拙", "逆势", "均衡", "锐进"]
lastnames = ["价值", "宏观", "系统", "成长"]

# 是否让四位交易员分别使用 DeepSeek 的不同模型，用来对比表现；
# 关闭时统一使用更便宜、更适合高频工具调用的 Flash
if USE_MANY_MODELS:
    model_names = [
        "deepseek-v4-pro",
        "deepseek-v4-pro",
        "deepseek-flash",
        "deepseek-flash",
    ]
    short_model_names = [
        "DeepSeek V4 Pro",
        "DeepSeek V4 Pro",
        "DeepSeek Flash",
        "DeepSeek Flash",
    ]
else:
    model_names = ["deepseek-flash"] * 4
    short_model_names = ["DeepSeek Flash"] * 4

#按照姓名，偏向，模型创建四个交易员对象
def create_traders() -> List[Trader]:
    """根据上面的名字/姓氏/模型配置，创建出四位交易员对象。"""
    traders = []
    for name, lastname, model_name in zip(names, lastnames, model_names):
        traders.append(Trader(name, lastname, model_name))
    return traders

#添加记录
#LogTracer（）：创建一个负责处理追踪数据的处理器
#add_trace_processor():把这个处理器注册到Agents SDK 中,
# 注册以后：SDK产生Trace数据时，就可以交给这个处理器处理

async def run_every_n_minutes():
    """调度循环：每隔 N 分钟，让所有交易员并发运行一轮（如果市场开盘的话）。"""
    add_trace_processor(LogTracer())
    ensure_strategies()
    traders = create_traders()
    interval = RUN_EVERY_N_MINUTES * 60
    while True:
        started = time.monotonic()
        if RUN_EVEN_WHEN_MARKET_IS_CLOSED or is_market_open():
            #用trader自己的run方法
            await asyncio.gather(*[trader.run() for trader in traders])
        else:
            print("Market is closed, skipping run")
        elapsed = time.monotonic() - started
        await asyncio.sleep(max(0.0, interval - elapsed))


if __name__ == "__main__":
    print(f"正在启动调度程序，每 {RUN_EVERY_N_MINUTES} 分钟运行一次")
    asyncio.run(run_every_n_minutes())
