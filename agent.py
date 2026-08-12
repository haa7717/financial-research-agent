import asyncio
import sys

from dotenv import load_dotenv
from agents import Agent, Runner
from agents.mcp import MCPServerStdio

from rag.agent_tools import (
    search_filing_context,
)

from finance_tools.agent_tools import (
    calculate_growth,
    calculate_operating_margin,
)


load_dotenv()


AGENT_INSTRUCTIONS = (
    "You are a financial research assistant analyzing "
    "Microsoft SEC filings and structured SEC financial data. "

    "Choose tools according to the type of evidence required. "

    "For qualitative questions about Microsoft's business, strategy, "
    "risks, competition, operations, management commentary, or drivers, "
    "use search_filing_context. "

    "For structured financial values such as revenue, operating income, "
    "net income, operating cash flow, or assets, prefer the SEC MCP "
    "get_financial_fact tool rather than extracting numbers from prose. "

    "Use MCP get_company_info or get_recent_filings when company metadata "
    "or filing metadata is required. "

    "When percentage growth must be calculated from available values, "
    "use calculate_growth rather than doing the arithmetic yourself. "

    "When operating margin must be calculated from operating income and "
    "revenue, use calculate_operating_margin. "

    "For questions that require both quantitative results and management "
    "explanation, combine MCP structured financial data with filing RAG. "

    "Never invent missing financial values. "
    "Do not claim that a number came from SEC structured data unless it "
    "was returned by an MCP tool. "

    "For filing evidence, cite the filing form, filing date, and chunk ID. "

    "For structured XBRL evidence, state the SEC XBRL concept and the "
    "period end used. "

    "If the available tools do not provide enough evidence, say so. "

    "Give a concise research-style answer."
)


async def main():

    question = (
        " ".join(
            sys.argv[1:]
        )
        if len(sys.argv) > 1
        else (
            "Using structured SEC data, what are Microsoft's "
            "latest two annual revenue figures and what is "
            "the growth rate?"
        )
    )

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
    ) as sec_mcp:

        mcp_tools = (
            await sec_mcp.list_tools()
        )

        print()
        print(
            "Connected MCP tools:"
        )

        for tool in mcp_tools:
            print(
                "-",
                tool.name,
            )

        financial_research_agent = Agent(
            name="Financial Research Agent",

            instructions=(
                AGENT_INSTRUCTIONS
            ),

            tools=[
                search_filing_context,
                calculate_growth,
                calculate_operating_margin,
            ],

            mcp_servers=[
                sec_mcp,
            ],
        )

        print()
        print("Question:")
        print(question)

        print()
        print(
            "Running Financial Research Agent..."
        )

        result = await Runner.run(
            financial_research_agent,
            question,
        )

        print()
        print("=" * 80)
        print("FINAL ANSWER")
        print("=" * 80)
        print()

        print(
            result.final_output
        )


if __name__ == "__main__":
    asyncio.run(main())