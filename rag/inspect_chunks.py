import json
import sys
from pathlib import Path


CHUNKS_PATH = Path(
    "data/processed/chunks.jsonl"
)


def load_chunks():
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


if __name__ == "__main__":

    query = (
        " ".join(sys.argv[1:])
        if len(sys.argv) > 1
        else "artificial intelligence"
    )

    chunks = load_chunks()

    matches = [
        chunk
        for chunk in chunks
        if query.lower()
        in chunk["text"].lower()
    ]

    print(
        f"Query: {query}"
    )

    print(
        f"Matches: {len(matches)}"
    )

    for chunk in matches[:3]:

        print("\n" + "=" * 80)

        print(
            "Chunk:",
            chunk["chunk_id"],
        )

        print(
            "Source:",
            chunk["form"],
            chunk["filing_date"],
        )

        print()

        print(
            chunk["text"][:1500]
        )