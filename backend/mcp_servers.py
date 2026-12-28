import os
from pathlib import Path
from dotenv import load_dotenv
from agents.mcp import MCPServerStdio, create_static_tool_filter

load_dotenv(override=True)

PROJECT_DIR = Path(__file__).resolve().parent.parent
MEMORY_DIR = PROJECT_DIR / "memory"
TIMEOUT = 120


def _stdio_env(**extra: str | None) -> dict[str, str]:
    """继承当前进程环境，再覆盖 MCP 服务器需要的变量。"""
    env = {key: value for key, value in os.environ.items() if value is not None}
    for key, value in extra.items():
        if value:
            env[key] = value
    return env


# 交易员使用项目自带的 A 股行情 MCP 服务器。
market_params = {
    "command": "uv",
    "args": ["run", "-m", "backend.market_server"],
    "cwd": str(PROJECT_DIR),
}

# 交易员使用账户、推送和 A 股行情三个 MCP 服务器。
def trader_mcp_servers() -> list[MCPServerStdio]:
    """交易员用到的 MCP 服务器：我们的账户服务器、推送通知服务器和市场数据服务器。"""
    params = [
        {"command": "uv", "args": ["run", "-m", "backend.accounts_server"], "cwd": str(PROJECT_DIR)},
        {"command": "uv", "args": ["run", "-m", "backend.push_server"], "cwd": str(PROJECT_DIR)},
        market_params,
    ]
    return [MCPServerStdio(p, client_session_timeout_seconds=TIMEOUT) for p in params]

#研究员用到的三个服务器：抓取网页（Fetch）、Tavily 网页搜索，以及记忆（Memory）
def researcher_mcp_servers(name: str) -> list[MCPServerStdio]:
    """研究员用到的 MCP 服务器：抓取网页（Fetch）、Tavily 网页搜索，以及记忆（Memory）。

    Tavily 的服务器提供了好几个工具；我们把它限制到只保留网页搜索这一个，
    这样研究员就会倾向于使用普通的搜索，而不是它那些更“重”的爬取或深度调研工具。
    """
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    fetch = MCPServerStdio(
        {"command": "uvx", "args": ["mcp-server-fetch"]},
        client_session_timeout_seconds=TIMEOUT,
    )
    search = MCPServerStdio(
        {
            "command": "npx",
            "args": ["-y", "tavily-mcp@latest"],
            "env": _stdio_env(TAVILY_API_KEY=os.getenv("TAVILY_API_KEY")),
        },
        client_session_timeout_seconds=TIMEOUT,
        tool_filter=create_static_tool_filter(allowed_tool_names=["tavily_search"]),
    )
    memory = MCPServerStdio(
        {
            "command": "npx",
            "args": ["-y", "mcp-memory-libsql"],
            "env": _stdio_env(LIBSQL_URL=f"file:{MEMORY_DIR / f'{name}.db'}"),
        },
        client_session_timeout_seconds=TIMEOUT,
    )
    return [fetch, search, memory]
