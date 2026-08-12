import json

from agents.decorators import tool

from rag.retriever import search_chunks


@tool
def search_filing_context(
    query: str,
    top_k: int = 5,
) -> str:
    """
    Search Microsoft SEC filing chunks for information relevant to a question.

    Args:
        query: The financial research question or topic to search for.
        top_k: The number of relevant filing chunks to return.
    """

    print()
    print(
        "[TOOL] search_filing_context called:",
        query,
    )

    results = search_chunks(
        query=query,
        top_k=top_k,
    )

    evidence = []

    for result in results:
        evidence.append(
            {
                "chunk_id": result["chunk_id"],
                "form": result["form"],
                "filing_date": result["filing_date"],
                "score": round(
                    result["score"],
                    4,
                ),
                "text": result["text"],
            }
        )

    return json.dumps(
        evidence,
        ensure_ascii=False,
        indent=2,
    )