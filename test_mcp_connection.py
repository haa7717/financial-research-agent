"""Smoke test for both MCP servers. Needs no LLM key.

The DART server answers from data/snapshots. The SEC call needs network access
and SEC_USER_AGENT, and is reported separately when unavailable.
"""
import asyncio
import json
import os
import sys

from agents.mcp import MCPServerStdio


async def call(module: str, calls: list[tuple[str, dict]]) -> None:
    async with MCPServerStdio(
        name=module,
        params={
            "command": sys.executable,
            "args": ["-m", module],
            "env": {"SEC_USER_AGENT": os.getenv("SEC_USER_AGENT", "")},
        },
        client_session_timeout_seconds=60,
    ) as server:
        print(f"\n{module}:", ", ".join(t.name for t in await server.list_tools()))
        for name, args in calls:
            result = await server.call_tool(name, args)
            text = "".join(getattr(item, "text", "") for item in result.content)
            print(f"  {name}({json.dumps(args, ensure_ascii=False)})")
            print("   ", text[:600].replace("\n", " "))


async def main() -> None:
    await call("mcp_server.dart_server", [
        ("get_dart_fact", {"company": "디와이파워", "metric": "revenue", "period": "2026Q3"}),
        ("get_dart_fact", {"company": "비츠로셀", "metric": "revenue", "period": "FY2026"}),
        ("list_model_mismatches", {"company": "디와이파워"}),
    ])
    await call("mcp_server.server", [
        ("get_financial_fact", {"ticker": "MSFT", "metric": "revenue", "form": "10-K", "limit": 2}),
    ])


if __name__ == "__main__":
    asyncio.run(main())
