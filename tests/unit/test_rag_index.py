import json
from pathlib import Path

import numpy as np
import pytest


CHUNKS_PATH = Path(
    "data/processed/chunks.jsonl"
)

EMBEDDINGS_PATH = Path(
    "data/index/embeddings.npy"
)


pytestmark = pytest.mark.skipif(
    not (CHUNKS_PATH.exists() and EMBEDDINGS_PATH.exists()),
    reason="RAG index not built. Requires SEC download and an OpenAI key.",
)


def test_rag_index_alignment():
    chunks = []

    with CHUNKS_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        for line in file:
            chunks.append(
                json.loads(line)
            )

    embeddings = np.load(
        EMBEDDINGS_PATH
    )

    assert len(chunks) > 0

    assert (
        len(chunks)
        == embeddings.shape[0]
    )

    assert (
        embeddings.shape[1]
        == 1536
    )


def test_embeddings_are_normalized():
    embeddings = np.load(
        EMBEDDINGS_PATH
    )

    norms = np.linalg.norm(
        embeddings,
        axis=1,
    )

    assert np.allclose(
        norms,
        1.0,
        atol=1e-5,
    )
