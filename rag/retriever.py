import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()


CHUNKS_PATH = Path(
    "data/processed/chunks.jsonl"
)

EMBEDDINGS_PATH = Path(
    "data/index/embeddings.npy"
)

INDEX_INFO_PATH = Path(
    "data/index/index_info.json"
)

EMBEDDING_MODEL = (
    "text-embedding-3-small"
)


def load_chunks() -> list[dict]:
    chunks = []

    with CHUNKS_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        for line in file:
            chunks.append(
                json.loads(line)
            )

    return chunks


def normalize_vector(
    vector: np.ndarray,
) -> np.ndarray:

    norm = np.linalg.norm(vector)

    if norm == 0:
        return vector

    return vector / norm


def embed_query(
    query: str,
) -> np.ndarray:

    client = OpenAI()

    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=query,
    )

    vector = np.array(
        response.data[0].embedding,
        dtype=np.float32,
    )

    return normalize_vector(
        vector
    )


def check_index(
    chunks: list[dict],
    embeddings: np.ndarray,
    info: dict,
    chunks_sha256: str,
) -> None:
    """
    Refuse an index that was not built from the current chunks.

    Equal row counts are not enough. Re-chunking a newer filing can give the
    same count while every vector points at different text.
    """

    problems = []

    if len(chunks) != len(embeddings):
        problems.append("chunk and embedding counts differ")

    if info.get("chunks_sha256") != chunks_sha256:
        problems.append("chunks.jsonl changed after the index was built")

    if info.get("embedding_model") != EMBEDDING_MODEL:
        problems.append("index was built with another embedding model")

    if len({c["chunk_id"] for c in chunks}) != len(chunks):
        problems.append("duplicate chunk IDs")

    missing = [
        c["chunk_id"]
        for c in chunks
        if not (c.get("accession_number") and c.get("period_end"))
    ]

    if missing:
        problems.append(
            f"{len(missing)} chunks have no accession number or period end"
        )

    if problems:
        raise ValueError(
            "RAG index is not usable: "
            + "; ".join(problems)
            + ". Run download_filings.py, rag/prepare_documents.py "
            "and rag/build_embeddings.py again."
        )


def allowed_indices(
    chunks: list[dict],
    ticker: str,
    form: str | None = None,
    filing_date: str | None = None,
) -> list[int]:
    """
    Restrict the search to one company, and optionally one form or filing.

    Similarity alone cannot tell companies or periods apart, so the filter
    runs before ranking. No match returns an empty list, never another company.
    """

    return [
        index
        for index, chunk in enumerate(chunks)
        if chunk["ticker"].upper() == ticker.upper()
        and (form is None or chunk["form"] == form)
        and (filing_date is None or chunk["filing_date"] == filing_date)
    ]


def rank(
    embeddings: np.ndarray,
    query_embedding: np.ndarray,
    indices: list[int],
    top_k: int,
) -> list[tuple[int, float]]:
    """Return (chunk index, cosine similarity) for the allowed chunks."""

    scores = embeddings[indices] @ query_embedding
    order = np.argsort(scores)[::-1][:top_k]

    return [
        (indices[int(i)], float(scores[i]))
        for i in order
    ]


def search_chunks(
    query: str,
    top_k: int = 5,
    ticker: str = "MSFT",
    form: str | None = None,
    filing_date: str | None = None,
) -> list[dict]:

    chunks = load_chunks()

    embeddings = np.load(
        EMBEDDINGS_PATH
    )

    check_index(
        chunks,
        embeddings,
        json.loads(INDEX_INFO_PATH.read_text(encoding="utf-8")),
        hashlib.sha256(CHUNKS_PATH.read_bytes()).hexdigest(),
    )

    indices = allowed_indices(
        chunks,
        ticker,
        form,
        filing_date,
    )

    if not indices:
        return []

    results = []

    for index, score in rank(
        embeddings,
        embed_query(query),
        indices,
        top_k,
    ):
        chunk = chunks[index].copy()
        chunk["score"] = score
        results.append(chunk)

    return results


if __name__ == "__main__":

    query = (
        " ".join(sys.argv[1:])
        if len(sys.argv) > 1
        else (
            "Why is Microsoft investing "
            "in AI infrastructure?"
        )
    )

    results = search_chunks(
        query=query,
        top_k=5,
    )

    print()
    print(
        "Query:",
        query,
    )

    for rank, result in enumerate(
        results,
        start=1,
    ):

        print()
        print("=" * 80)

        print(
            f"Rank {rank}"
        )

        print(
            "Score:",
            round(
                result["score"],
                4,
            ),
        )

        print(
            "Chunk:",
            result["chunk_id"],
        )

        print(
            "Source:",
            result["form"],
            result["filing_date"],
        )

        print()

        print(
            result["text"][:1500]
        )
