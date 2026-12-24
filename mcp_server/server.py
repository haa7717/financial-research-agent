import json

import requests
from dotenv import load_dotenv
from mcp.server import MCPServer

from sec_client import (
    HEADERS,
    get_cik_from_ticker,
    get_company_submissions,
    get_recent_filings as _get_recent_filings,
)
from mcp_server.xbrl import (
    METRIC_TO_CONCEPTS,
    select_observations,
)


load_dotenv()


mcp = MCPServer(
    "sec-financial-data"
)


@mcp.tool()
def get_company_info(
    ticker: str,
) -> str:
    """
    Get basic SEC company information for a US-listed company.

    Args:
        ticker: Stock ticker such as MSFT.
    """

    cik, company_name = get_cik_from_ticker(
        ticker
    )

    submissions = get_company_submissions(
        cik
    )

    result = {
        "ticker": ticker.upper(),
        "company_name": company_name,
        "cik": cik,
        "tickers": submissions.get(
            "tickers",
            [],
        ),
        "exchanges": submissions.get(
            "exchanges",
            [],
        ),
        "sic": submissions.get(
            "sic",
        ),
        "fiscal_year_end": submissions.get(
            "fiscalYearEnd",
        ),
    }

    return json.dumps(
        result,
        indent=2,
    )


@mcp.tool()
def get_recent_filings(
    ticker: str,
    limit: int = 6,
) -> str:
    """
    Get recent 10-K and 10-Q filing metadata from the SEC.

    Args:
        ticker: Stock ticker such as MSFT.
        limit: Maximum number of filings to return.
    """

    limit = max(
        1,
        min(limit, 20),
    )

    cik, company_name = get_cik_from_ticker(
        ticker
    )

    submissions = get_company_submissions(
        cik
    )

    filings = _get_recent_filings(
        submissions,
        forms=("10-K", "10-Q"),
        limit=limit,
    )

    result = {
        "ticker": ticker.upper(),
        "company_name": company_name,
        "cik": cik,
        "filings": filings,
    }

    return json.dumps(
        result,
        indent=2,
    )


@mcp.tool()
def get_financial_fact(
    ticker: str,
    metric: str,
    form: str = "10-K",
    limit: int = 4,
) -> str:
    """
    Get structured SEC XBRL financial observations.

    Supported metrics:
    revenue,
    operating_income,
    net_income,
    operating_cash_flow,
    assets.

    Use form="10-K" for annual observations.
    Use form="10-Q" for single-quarter observations.

    Args:
        ticker: Stock ticker such as MSFT.
        metric: Supported financial metric name.
        form: SEC filing form, either 10-K or 10-Q.
        limit: Maximum number of distinct period-end observations.
    """

    metric = metric.lower().strip()
    form = form.upper().strip()

    if metric not in METRIC_TO_CONCEPTS:
        return json.dumps(
            {
                "error": "Unsupported metric",
                "requested_metric": metric,
                "supported_metrics": list(
                    METRIC_TO_CONCEPTS.keys()
                ),
            },
            indent=2,
        )

    if form not in {
        "10-K",
        "10-Q",
    }:
        return json.dumps(
            {
                "error": "Unsupported form",
                "supported_forms": [
                    "10-K",
                    "10-Q",
                ],
            },
            indent=2,
        )

    limit = max(
        1,
        min(limit, 10),
    )

    cik, company_name = get_cik_from_ticker(
        ticker
    )

    best = None

    for concept in METRIC_TO_CONCEPTS[metric]:
        response = requests.get(
            "https://data.sec.gov/api/xbrl/companyconcept/"
            f"CIK{cik}/us-gaap/{concept}.json",
            headers=HEADERS,
            timeout=30,
        )

        # The issuer has never used this concept.
        if response.status_code == 404:
            continue

        response.raise_for_status()

        # Only USD facts are supported. Another unit is never substituted.
        observations = select_observations(
            response.json().get("units", {}).get("USD", []),
            metric=metric,
            form=form,
            limit=limit,
        )

        # An issuer may have stopped using a concept years ago, so prefer
        # the concept with the most recent period. Concepts are never mixed.
        if observations and (
            best is None
            or observations[0]["end"] > best["observations"][0]["end"]
        ):
            best = {
                "ticker": ticker.upper(),
                "company_name": company_name,
                "metric": metric,
                "taxonomy": "us-gaap",
                "concept": concept,
                "unit": "USD",
                "observations": observations,
            }

    if best is None:
        best = {
            "error": (
                "No USD observations matched the "
                "requested period definition."
            ),
            "ticker": ticker.upper(),
            "metric": metric,
            "form": form,
            "concepts_checked": list(METRIC_TO_CONCEPTS[metric]),
        }

    return json.dumps(
        best,
        indent=2,
    )


if __name__ == "__main__":
    mcp.run(
        transport="stdio"
    )
