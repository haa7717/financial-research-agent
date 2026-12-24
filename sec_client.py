import os

import requests
from dotenv import load_dotenv


load_dotenv()


SEC_USER_AGENT = os.getenv("SEC_USER_AGENT")

HEADERS = {
    "User-Agent": SEC_USER_AGENT or "",
    "Accept-Encoding": "gzip, deflate",
}


def require_user_agent():
    """
    SEC rejects automated requests without a contact in the User-Agent.
    Fail with a clear message instead of an unexplained 403.
    """

    if not SEC_USER_AGENT:
        raise RuntimeError(
            "SEC_USER_AGENT is not set. Add it to .env, "
            "for example: project-name your_email@example.com"
        )


def get_cik_from_ticker(ticker: str):
    """
    Find the SEC CIK and company name for a stock ticker.
    """

    require_user_agent()

    url = "https://www.sec.gov/files/company_tickers.json"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    companies = response.json()

    ticker = ticker.upper()

    for company in companies.values():

        if company["ticker"].upper() == ticker:

            cik = str(company["cik_str"]).zfill(10)
            company_name = company["title"]

            return cik, company_name

    raise ValueError(f"Ticker not found: {ticker}")


def get_company_submissions(cik: str):
    """
    Fetch a company's filing history from the SEC.
    """

    url = f"https://data.sec.gov/submissions/CIK{cik}.json"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    return response.json()


def get_recent_filings(
    submissions: dict,
    forms=("10-K", "10-Q"),
    limit: int = 10,
):
    """
    Return recent 10-K and 10-Q filings.
    """

    recent = submissions["filings"]["recent"]

    filings = []

    for i, form in enumerate(recent["form"]):

        if form in forms:

            filing = {
                "form": form,
                "filing_date": recent["filingDate"][i],
                "report_date": recent["reportDate"][i],
                "accession_number": recent["accessionNumber"][i],
                "primary_document": recent["primaryDocument"][i],
            }

            filings.append(filing)

        if len(filings) >= limit:
            break

    return filings


if __name__ == "__main__":

    cik, company_name = get_cik_from_ticker("MSFT")

    submissions = get_company_submissions(cik)

    filings = get_recent_filings(submissions)

    print(f"\nCompany: {company_name}")
    print(f"CIK: {cik}")

    print("\nRecent 10-K / 10-Q filings:")

    for filing in filings:
        print(
            filing["form"],
            filing["filing_date"],
            filing["accession_number"],
            filing["primary_document"],
        )
