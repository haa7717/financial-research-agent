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
    "You are a financial research assistant. You choose tools and write up "
    "evidence. You never calculate, convert units or recall figures yourself. "

    "US filings (Microsoft): use search_filing_context with the company's ticker "
    "for qualitative questions, and get_financial_fact for reported values. "
    "The period of a value is its `period` field. `filing_fiscal_year` only "
    "describes the filing that reported it. "

    "Korean filings (비츠로셀, 디와이파워): use get_dart_fact for reported values "
    "and list_model_mismatches for questions about the financial models. "
    "State whether a figure is consolidated (CFS) or separate (OFS), and whether "
    "it covers three months, year to date or a full year. "
    "Report mismatches as they are. Do not decide which side is right and do not "
    "suggest that the model was changed. "

    "Use calculate_growth for percentage growth and calculate_operating_margin "
    "for operating margin. Both inputs must share the same scope and period type. "

    "If a tool returns an error or no evidence, say that the figure could not be "
    "confirmed and give the reason. Never fill the gap with another company, "
    "another period or an estimate. "

    "Cite the form, filing date and chunk ID for US text, the XBRL concept and "
    "period for US values, and the receipt number and page for Korean values. "

    "Give a concise research-style answer in the language of the question."
)


def stdio_server(name: str, module: str) -> MCPServerStdio:
    return MCPServerStdio(
        name=name,
        params={
            "command": sys.executable,
            "args": ["-m", module],
        },
        cache_tools_list=True,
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

    async with (
        stdio_server("SEC Financial Data MCP", "mcp_server.server") as sec_mcp,
        stdio_server("DART Verification MCP", "mcp_server.dart_server") as dart_mcp,
    ):
        mcp_tools = (
            await sec_mcp.list_tools()
            + await dart_mcp.list_tools()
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
                dart_mcp,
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
