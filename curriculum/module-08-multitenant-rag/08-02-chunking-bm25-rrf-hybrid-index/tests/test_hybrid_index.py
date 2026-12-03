from __future__ import annotations

import pytest
from chunker import TextChunk, chunk_document, split_sentences
from hybrid_index import HybridIndex


def test_sentence_chunking_with_overlap_and_contextual_prefix() -> None:
    text = (
        "Sentence one explains key rotation.   "
        "Sentence two sets a 90 day limit! "
        "Sentence three requires audit logging?"
    )
    sentences = split_sentences(text)
    assert len(sentences) == 3

    chunks = chunk_document(
        "policy-doc",
        text,
        max_chars=80,
        overlap_sentences=1,
        context_prefix="Tenant Acme | Security Policy",
    )
    assert len(chunks) >= 2
    assert [c.chunk_id for c in chunks] == [f"policy-doc:{i}" for i in range(len(chunks))]
    assert all(c.context_prefix == "Tenant Acme | Security Policy" for c in chunks)
    assert chunks[0].text.startswith("Tenant Acme | Security Policy\n")
    # Overlap preserves boundary sentence across adjacent chunks
    assert "Sentence two sets a 90 day limit!" in chunks[0].text
    assert "Sentence two sets a 90 day limit!" in chunks[1].text


def test_chunk_document_forward_progress_and_oversized_sentence() -> None:
    long_sentence = "Alpha " * 30 + "end."
    chunks = chunk_document(
        "long-doc",
        f"{long_sentence} Second short sentence.",
        max_chars=40,
        overlap_sentences=5,
    )
    assert len(chunks) == 2
    assert chunks[0].chunk_id == "long-doc:0"
    assert chunks[1].chunk_id == "long-doc:1"
    assert "Second short sentence." in chunks[1].text

    with pytest.raises(ValueError):
        chunk_document("  ", "Hello world.")
    with pytest.raises(ValueError):
        chunk_document("doc", "Hello world.", max_chars=0)
    with pytest.raises(ValueError):
        chunk_document("doc", "Hello world.", overlap_sentences=-1)


def test_hybrid_bm25_and_vector_rrf_fusion() -> None:
    index = HybridIndex(k1=1.5, b=0.75, rrf_k=60)
    assert index.search("http_429", [1.0, 0.0]) == []

    c_lexical_only = TextChunk(
        "doc-lex:0",
        "doc-lex",
        0,
        "Legacy gateway middleware logs internal status metadata whenever http_429 triggers during burst traffic.",
    )
    c_vector_only = TextChunk("doc-vec:0", "doc-vec", 0, "Apply backoff when requests are throttled.")
    c_both = TextChunk(
        "doc-both:0",
        "doc-both",
        0,
        "Rate limiter returns http_429 on burst limit.",
    )

    index.add_chunks(
        [
            (c_lexical_only, [0.1, 0.9]),
            (c_vector_only, [0.95, 0.05]),
            (c_both, [0.92, 0.08]),
        ]
    )

    results = index.search("http_429", [1.0, 0.0], top_k=3)
    assert [r.chunk.chunk_id for r in results] == ["doc-both:0", "doc-lex:0", "doc-vec:0"]
    assert results[0].bm25_rank == 1
    assert results[0].vector_rank == 2

    vec_only_res = next(r for r in results if r.chunk.chunk_id == "doc-vec:0")
    assert vec_only_res.bm25_score == 0.0
    assert vec_only_res.bm25_rank is None
    assert vec_only_res.vector_rank == 1
    assert vec_only_res.rrf_score == pytest.approx(1.0 / (60 + 1))


def test_hybrid_index_validation_and_deterministic_ties() -> None:
    index = HybridIndex(rrf_k=60)
    c_b = TextChunk("b:0", "b", 0, "Shared token alpha.")
    c_a = TextChunk("a:0", "a", 0, "Shared token alpha.")
    index.add_chunks([(c_b, [1.0, 0.0]), (c_a, [1.0, 0.0])])

    results = index.search("alpha", [1.0, 0.0], top_k=2)
    assert [r.chunk.chunk_id for r in results] == ["a:0", "b:0"]

    with pytest.raises(ValueError):
        index.add_chunks([(TextChunk("a:0", "a", 0, "Duplicate"), [1.0, 0.0])])
    with pytest.raises(ValueError):
        index.add_chunks([(TextChunk("c:0", "c", 0, "Bad dim"), [1.0, 0.0, 0.0])])
    with pytest.raises(ValueError):
        index.search("alpha", [1.0], top_k=1)
