import mcp
from pathlib import Path
from mcp.client.stdio import stdio_client
from mcp import StdioServerParameters

# 以 stdio 方式启动账户 MCP 服务器（accounts_server.py）的连接参数
#启动命令为（子进程执行）：uv run -m backend.accounts_server
params = StdioServerParameters(
    command="uv",
    args=["run", "-m", "backend.accounts_server"],
    cwd=str(Path(__file__).resolve().parent.parent),
    env=None,
)

#读取账户信息-客户端函数，
async def read_accounts_resource(name):
    """通过 MCP 客户端连接账户服务器，读取指定账户的完整信息（资源 URI：accounts://accounts_server/{name}）。"""
    #拿到通过 stdin/stdout 通信的一对流（一般是 read、write
    async with stdio_client(params) as streams:
        #mcp.ClientSession:MCP客户端会话：表示我和某个MCP服务器已经连上了，接下来用这个对象跟它说话
        #*streams:把读写流拆开传给ClientSession，建立一个MCP客户端会话
        #关闭-每个交易员都重新建立一个账户客户端
        async with mcp.ClientSession(*streams) as session:
            #握手
            #MCP规定：真正读写前必须先握手
            await session.initialize()
            #session.read_resource：读资源
            result = await session.read_resource(f"accounts://accounts_server/{name}")
            return result.contents[0].text

async def read_strategy_resource(name):
    """通过 MCP 客户端连接账户服务器，读取指定账户当前的投资策略（资源 URI：accounts://strategy/{name}）。"""
    async with stdio_client(params) as streams:
        async with mcp.ClientSession(*streams) as session:
            await session.initialize()
            result = await session.read_resource(f"accounts://strategy/{name}")
            return result.contents[0].text
