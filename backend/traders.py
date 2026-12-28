"""
Trader(交易员)
traders.py 是项目的大脑组装层：定义了 Trader 
    怎么选模型
    研究员怎么造
    交易员一整轮怎么跑
   -- trading_floor  ──定时──►  Trader.run()
                              │
                              ├─ 启动 MCP（accounts / push / market + 研究员的 fetch/search/memory）
                              ├─ 创建 Researcher，并 as_tool 挂到 Trader
                              ├─ 读账户 + 策略，拼本轮任务消息
                              └─ Runner.run(交易员 agent)
"""
from contextlib import AsyncExitStack
from .accounts_client import read_accounts_resource, read_strategy_resource
from .tracers import make_trace_id
from agents import Agent, Tool, Runner, OpenAIChatCompletionsModel, ModelSettings, trace
from openai import AsyncOpenAI
from dotenv import load_dotenv
import os
import json
from .templates import (
    researcher_instructions,
    trader_instructions,
    trade_message,
    rebalance_message,
    research_tool,
)
from .mcp_servers import trader_mcp_servers, researcher_mcp_servers

load_dotenv(override=True)

# 优先使用 .env 里的 DEEPSEEK_KEY，兼容 DEEPSEEK_API_KEY
deepseek_api_key = os.getenv("DEEPSEEK_KEY") or os.getenv("DEEPSEEK_API_KEY")

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
DEEPSEEK_MODEL_ALIASES = {
    "deepseek-v4-flash": "deepseek-flash",
    "deepseek-v4-flash-vision-exp": "deepseek-flash",
}

MAX_TURNS = 30  # 一次 agent 运行中，工具调用循环最多进行的轮数

# 新版 openai SDK 不允许 api_key=None，缺 key 时用占位符，避免 import 阶段就崩；
# 真正调用时如果没配 DEEPSEEK_KEY，会在请求时报 401。
def _openai_client(base_url: str, api_key: str | None) -> AsyncOpenAI:
    return AsyncOpenAI(base_url=base_url, api_key=api_key or "missing-api-key")


deepseek_client = _openai_client(DEEPSEEK_BASE_URL, deepseek_api_key)


def resolve_deepseek_model(model_name: str) -> str:
    """把旧模型别名归一成当前 DeepSeek 官方模型名。"""
    return DEEPSEEK_MODEL_ALIASES.get(model_name, model_name)


def get_model(model_name: str):
    """全部模型走 DeepSeek 官方接口，密钥使用 DEEPSEEK_KEY。"""
    return OpenAIChatCompletionsModel(
        model=resolve_deepseek_model(model_name),
        openai_client=deepseek_client,
    )


def deepseek_model_settings() -> ModelSettings:
    """交易员和研究员都要反复调用工具，关闭思考模式以避免回传 reasoning_content 失败。"""
    return ModelSettings(extra_body={"thinking": {"type": "disabled"}})

#研究员agent：介绍：研究员介绍，模型，研究员对应的mcp
async def get_researcher(mcp_servers, model_name) -> Agent:
    """创建研究员 agent：配上一组 MCP 服务器（搜索、抓取网页、知识图谱记忆）。"""
    researcher = Agent(
        name="Researcher",
        instructions=researcher_instructions(),
        model=get_model(model_name),
        model_settings=deepseek_model_settings(),
        mcp_servers=mcp_servers,
    )
    return researcher

#将研究员包装成工具，工具介绍-研究员工具介绍
async def get_researcher_tool(mcp_servers, model_name) -> Tool:
    """把研究员 agent 包装成一个工具，供交易员 agent 在需要调研时调用。"""
    researcher = await get_researcher(mcp_servers, model_name)
    return researcher.as_tool(tool_name="Researcher", tool_description=research_tool())


class Trader:
    """一位交易员：持有自己的名字、模型、agent 实例，并在“主动寻找机会”和
    “检视再平衡”两种模式之间交替运行。"""

    def __init__(self, name: str, lastname="Trader", model_name=DEFAULT_MODEL):
        self.name = name
        self.lastname = lastname
        self.agent = None
        self.model_name = model_name
        self.do_trade = True  # True 表示这一轮要主动寻找新机会；False 表示这一轮只做再平衡

#创建交易员agent：交易员介绍，模型，交易员对应的mcp，将研究员包装成工具，挂载到交易员agent
    async def create_agent(self, trader_mcp_servers, researcher_mcp_servers) -> Agent:
        """构建这位交易员的 agent：配上研究员工具，以及账户/推送/行情等 MCP 服务器。"""
        #工具：研究员agent（挂载研究员的介绍，mcp）->as_tool包装成工具（工具介绍-研究员工具介绍）
        tool = await get_researcher_tool(researcher_mcp_servers, self.model_name)
        self.agent = Agent(
            name=self.name,
            instructions=trader_instructions(self.name),
            model=get_model(self.model_name),
            model_settings=deepseek_model_settings(),
            tools=[tool],
            mcp_servers=trader_mcp_servers,
        )
        return self.agent

    async def get_account_report(self) -> str:
        """读取账户当前状态（去掉体积较大的历史市值时间序列），用作提示词的一部分。"""
        #拿到一整段账户 JSON 文本（持仓、现金、策略相关字段等，通常还带历史市值序列）。
        account = await read_accounts_resource(self.name)
        #文本 → Python 字典，方便改内容
        account_json = json.loads(account)
        #删掉「组合市值时间序列」。这段往往很长，塞进 prompt 又贵又没必要；第二个参数 None 表示没有这个键也不报错
        account_json.pop("portfolio_value_time_series", None)
        #再序列化成字符串，后面交给 trade_message / rebalance_message 拼进本轮任务消息。
        return json.dumps(account_json)

    async def run_agent(self, trader_mcp_servers, researcher_mcp_servers):
        """构建 agent，读取账户和策略，拼出这一轮的任务消息，然后运行整个 agent 循环。"""
        #创建交易员agent
        self.agent = await self.create_agent(trader_mcp_servers, researcher_mcp_servers)
        
        #账户现状：
        account = await self.get_account_report()
        #策略：
        strategy = await read_strategy_resource(self.name)
        #消息：交易轮（do_trade=True）：按策略，当前账户现状，找新闻、开新仓
        #再平衡轮（do_trade=False）：只看现有持仓，该调仓再调，不强调挖新标的
        #   三元表达式：A if 条件 else B：如果条件为真，则返回A，否则返回B
        message = (
            trade_message(self.name, strategy, account)
            if self.do_trade
            else rebalance_message(self.name, strategy, account)
        )
        await Runner.run(self.agent, message, max_turns=MAX_TURNS)

#启动并管理本轮需要使用的MCP服务器，等交易员任务执行完毕后，自动关闭这些连接
    async def run_with_mcp_servers(self):
        """用 AsyncExitStack 统一管理这一轮用到的所有 MCP 服务器连接的生命周期。"""
        async with AsyncExitStack() as stack:
            trader_servers = [
                await stack.enter_async_context(server) for server in trader_mcp_servers()
            ]
            researcher_servers = [
                await stack.enter_async_context(server)
                for server in researcher_mcp_servers(self.name)
            ]
            #建立好交易员和研究员的MCP进程管理后，运行
            await self.run_agent(trader_servers, researcher_servers)

    async def run_with_trace(self):
        """给这一轮运行包上一个具体追踪名的 trace，方便在追踪日志里区分不同交易员、不同模式的运行。"""
        trace_name = f"{self.name}-trading" if self.do_trade else f"{self.name}-rebalancing"
        #trace_id:生成一个用于跟踪的唯一ID
        trace_id = make_trace_id(f"{self.name.lower()}")
        with trace(trace_name, trace_id=trace_id):
            await self.run_with_mcp_servers()

    #self:每轮交易员对象
    async def run(self):
        """对外的入口：运行这一轮，捕获异常避免整个调度进程崩溃，
        并且在“主动寻找机会”和“再平衡”两种模式之间交替切换。"""
        try:
            await self.run_with_trace()
        except Exception as e:
            print(f"Error running trader {self.name}: {e}")
            return
        # 只有本轮成功结束后，才在“寻找机会”和“再平衡”之间切换
        self.do_trade = not self.do_trade
