import json
from datetime import date

import requests
from dotenv import load_dotenv
from mcp.server import MCPServer

from sec_client import (
    HEADERS,
    get_cik_from_ticker,
    get_company_submissions,
    get_recent_filings as _get_recent_filings,
)


load_dotenv()


mcp = MCPServer(
    "sec-financial-data"
)


METRIC_TO_CONCEPT = {
    "revenue": "RevenueFromContractWithCustomerExcludingAssessedTax",
    "operating_income": "OperatingIncomeLoss",
    "net_income": "NetIncomeLoss",
    "operating_cash_flow": "NetCashProvidedByUsedInOperatingActivities",
    "assets": "Assets",
}


def get_duration_days(
    observation: dict,
) -> int | None:
    """
    Return the number of days covered by a duration XBRL fact.

    Instant facts such as assets do not have a start date,
    so they return None.
    """

    start = observation.get("start")
    end = observation.get("end")

    if not start or not end:
        return None

    start_date = date.fromisoformat(start)
    end_date = date.fromisoformat(end)

    return (
        end_date - start_date
    ).days


def matches_requested_period(
    observation: dict,
    metric: str,
    form: str,
) -> bool:
    """
    Check whether an SEC XBRL observation matches
    the requested annual or single-quarter period.
    """

    if observation.get("form") != form:
        return False

    # Assets are balance-sheet instant facts.
    # They have an end date but normally no start date.
    if metric == "assets":
        return bool(
            observation.get("end")
        )

    duration_days = get_duration_days(
        observation
    )

    if duration_days is None:
        return False

    # Annual income/cash-flow facts should cover
    # approximately one fiscal year.
    if form == "10-K":
        return (
            observation.get("fp") == "FY"
            and 300 <= duration_days <= 400
        )

    # For 10-Q, keep approximately one-quarter facts.
    # This excludes 6-month and 9-month YTD observations.
    if form == "10-Q":
        return (
            60 <= duration_days <= 120
        )

    return False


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

    if metric not in METRIC_TO_CONCEPT:
        return json.dumps(
            {
                "error": "Unsupported metric",
                "requested_metric": metric,
                "supported_metrics": list(
                    METRIC_TO_CONCEPT.keys()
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

    concept = METRIC_TO_CONCEPT[
        metric
    ]

    url = (
        "https://data.sec.gov/api/xbrl/"
        "companyconcept/"
        f"CIK{cik}/"
        f"us-gaap/{concept}.json"
    )

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    units = data.get(
        "units",
        {},
    )

    if not units:
        return json.dumps(
            {
                "error": "No units returned by SEC",
                "metric": metric,
                "concept": concept,
            },
            indent=2,
        )

    if "USD" in units:
        unit = "USD"
    else:
        unit = next(
            iter(units)
        )

    observations = [
        observation
        for observation in units[unit]
        if matches_requested_period(
            observation=observation,
            metric=metric,
            form=form,
        )
    ]

    if not observations:
        return json.dumps(
            {
                "error": (
                    "No observations matched the "
                    "requested period definition."
                ),
                "ticker": ticker.upper(),
                "metric": metric,
                "form": form,
                "concept": concept,
            },
            indent=2,
        )

    # The same historical period may be repeated
    # in later filings as a comparative figure.
    # Keep the most recently filed observation
    # for each distinct period end.
    latest_by_period_end = {}

    for observation in observations:

        period_end = observation.get(
            "end"
        )

        if not period_end:
            continue

        existing = (
            latest_by_period_end.get(
                period_end
            )
        )

        if (
            existing is None
            or observation.get(
                "filed",
                "",
            )
            > existing.get(
                "filed",
                "",
            )
        ):
            latest_by_period_end[
                period_end
            ] = observation

    selected = sorted(
        latest_by_period_end.values(),
        key=lambda item: item.get(
            "end",
            "",
        ),
        reverse=True,
    )[:limit]

    compact_observations = []

    for observation in selected:

        compact_observations.append(
            {
                "value": observation.get(
                    "val"
                ),
                "unit": unit,
                "start": observation.get(
                    "start"
                ),
                "end": observation.get(
                    "end"
                ),
                "duration_days": get_duration_days(
                    observation
                ),
                "filed": observation.get(
                    "filed"
                ),
                "form": observation.get(
                    "form"
                ),
                "fiscal_year": observation.get(
                    "fy"
                ),
                "fiscal_period": observation.get(
                    "fp"
                ),
                "frame": observation.get(
                    "frame"
                ),
                "accession_number": observation.get(
                    "accn"
                ),
            }
        )

    result = {
        "ticker": ticker.upper(),
        "company_name": company_name,
        "metric": metric,
        "taxonomy": "us-gaap",
        "concept": concept,
        "unit": unit,
        "observations": compact_observations,
    }

    return json.dumps(
        result,
        indent=2,
    )


if __name__ == "__main__":
    mcp.run(
        transport="stdio"
    )