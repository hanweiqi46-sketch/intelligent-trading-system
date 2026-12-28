from mcp.server.mcpserver import MCPServer
from .market import get_share_price

# 市场数据 MCP 服务器：查询沪深 A 股当前价格
mcp = MCPServer("market_server")

@mcp.tool()
async def lookup_share_price(symbol: str) -> float:
    """This tool provides the current price of the given stock symbol.

    Args:
        symbol: the symbol of the stock
    """
    return get_share_price(symbol)

if __name__ == "__main__":
    mcp.run(transport='stdio')
