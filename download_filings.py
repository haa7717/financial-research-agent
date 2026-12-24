import json
from pathlib import Path

import requests

from sec_client import (
    HEADERS,
    get_cik_from_ticker,
    get_company_submissions,
    get_recent_filings,
)


def build_filing_url(
    cik: str,
    accession_number: str,
    primary_document: str,
):
    cik_without_zeros = str(int(cik))
    accession_without_hyphens = accession_number.replace("-", "")

    return (
        "https://www.sec.gov/Archives/edgar/data/"
        f"{cik_without_zeros}/"
        f"{accession_without_hyphens}/"
        f"{primary_document}"
    )


def select_latest_filings(filings: list):
    selected = {}

    for filing in filings:
        form = filing["form"]

        if form not in selected:
            selected[form] = filing

        if "10-K" in selected and "10-Q" in selected:
            break

    return list(selected.values())


def download_filing(
    filing: dict,
    cik: str,
    ticker: str,
    output_dir: Path,
):
    url = build_filing_url(
        cik=cik,
        accession_number=filing["accession_number"],
        primary_document=filing["primary_document"],
    )

    print(f"\nDownloading {filing['form']}...")
    print("URL:", url)

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30,
    )

    response.raise_for_status()

    filename = (
        f"{ticker}_"
        f"{filing['form']}_"
        f"{filing['filing_date']}.htm"
    )

    output_path = output_dir / filename

    output_path.write_bytes(response.content)

    # Filing identity that the HTML filename cannot carry.
    output_path.with_suffix(".json").write_text(
        json.dumps(
            {
                "accession_number": filing["accession_number"],
                "period_end": filing.get("report_date"),
                "source_url": url,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("Saved to:", output_path)
    print("File size:", len(response.content), "bytes")

    return output_path


if __name__ == "__main__":
    ticker = "MSFT"

    output_dir = Path("data/raw")
    output_dir.mkdir(parents=True, exist_ok=True)

    cik, company_name = get_cik_from_ticker(ticker)

    submissions = get_company_submissions(cik)

    filings = get_recent_filings(
        submissions,
        forms=("10-K", "10-Q"),
        limit=20,
    )

    selected_filings = select_latest_filings(filings)

    print("Company:", company_name)
    print("CIK:", cik)

    for filing in selected_filings:
        download_filing(
            filing=filing,
            cik=cik,
            ticker=ticker,
            output_dir=output_dir,
        )
