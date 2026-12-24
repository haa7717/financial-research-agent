import json

import numpy as np

import rag.retriever as retriever
from rag.prepare_documents import parse_file_metadata
from rag.retriever import allowed_indices, rank

CHUNKS = [
    {"ticker": "MSFT", "form": "10-K", "filing_date": "2026-07-29"},
    {"ticker": "MSFT", "form": "10-Q", "filing_date": "2026-10-28"},
    {"ticker": "AAPL", "form": "10-K", "filing_date": "2026-10-30"},
]


def test_other_company_is_excluded_even_when_more_similar():
    embeddings = np.array([[0.6, 0.8], [0.8, 0.6], [1.0, 0.0]], dtype=np.float32)
    hits = rank(embeddings, np.array([1.0, 0.0], dtype=np.float32), allowed_indices(CHUNKS, "msft"), 5)

    assert [i for i, _ in hits] == [1, 0]


def test_form_and_date_filters():
    assert allowed_indices(CHUNKS, "MSFT", form="10-K") == [0]
    assert allowed_indices(CHUNKS, "MSFT", filing_date="2020-01-01") == []


def test_unknown_company_returns_nothing_without_calling_the_api(monkeypatch):
    monkeypatch.setattr(retriever, "load_chunks", lambda: CHUNKS)
    monkeypatch.setattr(retriever.np, "load", lambda _: np.zeros((3, 2)))
    monkeypatch.setattr(retriever, "embed_query", lambda _: (_ for _ in ()).throw(AssertionError("API called")))

    assert retriever.search_chunks("risk", ticker="NVDA") == []


def test_chunk_metadata_reads_filing_identity(tmp_path):
    html = tmp_path / "MSFT_10-K_2026-07-29.htm"
    html.with_suffix(".json").write_text(json.dumps({"accession_number": "0001193125-26-323660"}))

    assert parse_file_metadata(html)["accession_number"] == "0001193125-26-323660"
