import json

from agents import function_tool

from rag.retriever import search_chunks


@function_tool
def search_filing_context(
    query: str,
    ticker: str,
    form: str | None = None,
    filing_date: str | None = None,
    top_k: int = 5,
) -> str:
    """
    Search indexed SEC filing chunks of one company for qualitative information.

    Args:
        query: The financial research question or topic to search for.
        ticker: Company ticker. Only chunks of this company are searched.
        form: Optional filter, 10-K or 10-Q.
        filing_date: Optional filter for one filing, YYYY-MM-DD.
        top_k: The number of relevant filing chunks to return.
    """

    print(
        "[TOOL] search_filing_context called:",
        ticker,
        form,
        filing_date,
        query,
    )

    results = search_chunks(
        query=query,
        top_k=top_k,
        ticker=ticker,
        form=form,
        filing_date=filing_date,
    )

    if not results:
        return json.dumps(
            {
                "error": (
                    "No indexed filing matches this company, form and date. "
                    "Do not answer from another company's filing."
                ),
                "ticker": ticker,
                "form": form,
                "filing_date": filing_date,
            }
        )

    fields = (
        "chunk_id",
        "ticker",
        "form",
        "filing_date",
        "period_end",
        "accession_number",
        "source_url",
        "text",
    )

    return json.dumps(
        [
            {key: r.get(key) for key in fields}
            | {"score": round(r["score"], 4)}
            for r in results
        ],
        ensure_ascii=False,
        indent=2,
    )
