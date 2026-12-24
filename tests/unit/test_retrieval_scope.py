import json

import numpy as np
import pytest

import rag.retriever as retriever
from rag.prepare_documents import chunk_text, parse_file_metadata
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


def test_unknown_company_returns_nothing_without_calling_the_api(monkeypatch, tmp_path):
    monkeypatch.setattr(retriever, "load_chunks", lambda: CHUNKS)
    monkeypatch.setattr(retriever.np, "load", lambda _: np.zeros((3, 2)))
    monkeypatch.setattr(retriever, "check_index", lambda *_: None)
    monkeypatch.setattr(retriever, "INDEX_INFO_PATH", tmp_path / "i.json")
    monkeypatch.setattr(retriever, "CHUNKS_PATH", tmp_path / "c.jsonl")
    (tmp_path / "i.json").write_text("{}")
    (tmp_path / "c.jsonl").write_text("")
    monkeypatch.setattr(retriever, "embed_query", lambda _: (_ for _ in ()).throw(AssertionError("API called")))

    assert retriever.search_chunks("risk", ticker="NVDA") == []


def test_chunk_metadata_reads_filing_identity(tmp_path):
    html = tmp_path / "MSFT_10-K_2026-07-29.htm"
    html.with_suffix(".json").write_text(json.dumps({"accession_number": "0001193125-26-323660"}))

    assert parse_file_metadata(html)["accession_number"] == "0001193125-26-323660"


def _chunk(i, **kw):
    return {"chunk_id": f"MSFT_10-K_2026-07-29_{i:04d}", "accession_number": "A", "period_end": "2026-06-30"} | kw


def test_stale_or_incomplete_index_is_refused():
    chunks, vectors = [_chunk(0), _chunk(1)], np.zeros((2, 2))
    info = {"chunks_sha256": "x", "embedding_model": retriever.EMBEDDING_MODEL}
    retriever.check_index(chunks, vectors, info, "x")

    for bad_chunks, bad_info, digest, message in [
        (chunks, info, "y", "changed after"),                                   # 개수는 같고 내용만 바뀐 경우
        ([_chunk(0), _chunk(0)], info, "x", "duplicate"),
        ([_chunk(0), _chunk(1, period_end=None)], info, "x", "no accession"),
        (chunks, info | {"embedding_model": "other"}, "x", "another embedding model"),
    ]:
        with pytest.raises(ValueError, match=message):
            retriever.check_index(bad_chunks, vectors, bad_info, digest)


def test_chunks_cover_the_whole_text_in_order():
    words = [f"w{i}" for i in range(1000)]
    chunks = [c.split() for c in chunk_text(" ".join(words), 450, 75)]

    assert chunks[0][-75:] == chunks[1][:75]
    assert chunks[0] + [w for c in chunks[1:] for w in c[75:]] == words
