import hashlib
import json
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()


CHUNKS_PATH = Path("data/processed/chunks.jsonl")

INDEX_DIR = Path("data/index")
EMBEDDINGS_PATH = INDEX_DIR / "embeddings.npy"
INDEX_INFO_PATH = INDEX_DIR / "index_info.json"

EMBEDDING_MODEL = "text-embedding-3-small"
BATCH_SIZE = 50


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


def normalize_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(
        matrix,
        axis=1,
        keepdims=True,
    )

    norms = np.clip(
        norms,
        1e-12,
        None,
    )

    return matrix / norms


def build_embeddings():
    INDEX_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    chunks = load_chunks()

    if not chunks:
        raise ValueError(
            "No chunks found."
        )

    print(
        "Chunks loaded:",
        len(chunks),
    )

    client = OpenAI()

    all_embeddings = []
    total_tokens = 0

    for start in range(
        0,
        len(chunks),
        BATCH_SIZE,
    ):
        end = min(
            start + BATCH_SIZE,
            len(chunks),
        )

        batch = chunks[start:end]

        texts = [
            chunk["text"]
            for chunk in batch
        ]

        print(
            f"Embedding chunks {start} to {end - 1}..."
        )

        response = client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=texts,
        )

        ordered_data = sorted(
            response.data,
            key=lambda item: item.index,
        )

        batch_embeddings = [
            item.embedding
            for item in ordered_data
        ]

        all_embeddings.extend(
            batch_embeddings
        )

        total_tokens += (
            response.usage.total_tokens
        )

    embedding_matrix = np.array(
        all_embeddings,
        dtype=np.float32,
    )

    embedding_matrix = normalize_rows(
        embedding_matrix
    )

    np.save(
        EMBEDDINGS_PATH,
        embedding_matrix,
    )

    index_info = {
        "embedding_model": EMBEDDING_MODEL,
        "num_chunks": len(chunks),
        "chunks_sha256": hashlib.sha256(
            CHUNKS_PATH.read_bytes()
        ).hexdigest(),
        "embedding_dimension": int(
            embedding_matrix.shape[1]
        ),
        "total_embedding_tokens": total_tokens,
    }

    INDEX_INFO_PATH.write_text(
        json.dumps(
            index_info,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("Embedding index created.")
    print(
        "Shape:",
        embedding_matrix.shape,
    )
    print(
        "Tokens used:",
        total_tokens,
    )
    print(
        "Saved to:",
        EMBEDDINGS_PATH,
    )


if __name__ == "__main__":
    build_embeddings()
