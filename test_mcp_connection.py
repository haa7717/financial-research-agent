import asyncio
import sys

from agents.mcp import MCPServerStdio


async def main():

    async with MCPServerStdio(
        name="SEC Financial Data MCP",
        params={
            "command": sys.executable,
            "args": [
                "-m",
                "mcp_server.server",
            ],
        },
        cache_tools_list=True,
    ) as server:

        tools = await server.list_tools()

        print(
            "MCP connection successful."
        )

        print(
            "\nAvailable MCP tools:"
        )

        for tool in tools:
            print(
                "-",
                tool.name,
            )

        print(
            "\nTesting get_company_info..."
        )

        result = await server.call_tool(
            "get_company_info",
            {
                "ticker": "MSFT",
            },
        )

        for item in result.content:
            text = getattr(
                item,
                "text",
                None,
            )

            if text:
                print(text)

        print(
            "\nTesting get_financial_fact..."
        )

        result = await server.call_tool(
            "get_financial_fact",
            {
                "ticker": "MSFT",
                "metric": "revenue",
                "form": "10-K",
                "limit": 3,
            },
        )

        for item in result.content:
            text = getattr(
                item,
                "text",
                None,
            )

            if text:
                print(text)


if __name__ == "__main__":
    asyncio.run(main())