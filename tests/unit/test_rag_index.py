import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from rag.retriever import check_index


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


def test_index_was_built_from_the_current_chunks():
    """Each chunk must also be found verbatim in the parsed filing text."""
    raw = CHUNKS_PATH.read_bytes()
    chunks = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    info = json.loads(Path("data/index/index_info.json").read_text(encoding="utf-8"))

    check_index(chunks, np.load(EMBEDDINGS_PATH), info, hashlib.sha256(raw).hexdigest())

    for name in {c["source_file"] for c in chunks}:
        text = " ".join(Path("data/processed", Path(name).stem + ".txt").read_text(encoding="utf-8").split())
        assert all(c["text"] in text for c in chunks if c["source_file"] == name)
