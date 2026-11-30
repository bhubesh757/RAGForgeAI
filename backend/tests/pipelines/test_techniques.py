"""Pure retrieval techniques."""

from app.pipelines.techniques import (
    Candidate,
    bm25_rerank,
    bm25_scores,
    compress,
    lexical_groundedness,
    maximal_marginal_relevance,
    reciprocal_rank_fusion,
    tokenize,
)
from tests.pipelines.fakes import make_candidate


def cand(
    chunk_id: str,
    *,
    source: str = "vector",
    embedding: tuple[float, ...] | None = None,
    content: str = "x",
) -> Candidate:
    return Candidate(
        chunk_id=chunk_id,
        document_id="d",
        knowledge_base_id="k",
        document_name="n",
        chunk_index=0,
        content=content,
        score=0.0,
        embedding=embedding,
        sources=(source,),
    )


def test_tokenize_lowercases_and_drops_stopwords() -> None:
    assert tokenize("What is the Refund Policy for KV-4471?") == [
        "refund",
        "policy",
        "kv",
        "4471",
    ]
    assert tokenize("₹500 off 20%") == ["₹500", "off", "20%"]
    assert tokenize("") == []


def test_bm25_scores_rank_matching_documents() -> None:
    docs = ["refund within thirty days", "shipping takes two days", "refund refund refund policy"]
    scores = bm25_scores("refund policy", docs)
    assert len(scores) == 3
    assert scores[1] == 0.0
    assert scores[2] > scores[0] > 0
    assert bm25_scores("anything", []) == []
    assert bm25_scores("", docs) == [0.0, 0.0, 0.0]


def test_rrf_orders_dedupes_and_merges_found_by() -> None:
    a, b, c = "a", "b", "c"
    ranking_v = [cand(a, source="vector"), cand(b, source="vector")]
    ranking_k = [cand(b, source="keyword"), cand(c, source="keyword")]
    fused = reciprocal_rank_fusion([ranking_v, ranking_k], k=60)
    assert [x.chunk_id for x in fused] == ["b", "a", "c"]  # b is in both lists
    assert len(fused) == 3
    by_id = {x.chunk_id: x for x in fused}
    assert by_id["b"].sources == ("vector", "keyword")
    assert by_id["b"].score == round(1 / 62 + 1 / 61, 6)
    assert by_id["a"].sources == ("vector",)
    assert reciprocal_rank_fusion([]) == []


def test_rrf_tie_break_is_deterministic() -> None:
    fused = reciprocal_rank_fusion([[cand("z")], [cand("y")]])
    assert [x.chunk_id for x in fused] == ["y", "z"]


def test_mmr_prefers_diverse_over_duplicates() -> None:
    query = (1.0, 0.0)
    near_dup_1 = cand("d1", embedding=(1.0, 0.0))
    near_dup_2 = cand("d2", embedding=(1.0, 0.01))
    diverse = cand("v", embedding=(0.7, 0.7))
    picked = maximal_marginal_relevance(
        query, [near_dup_1, near_dup_2, diverse], k=2, lambda_mult=0.3
    )
    assert [p.chunk_id for p in picked] == ["d1", "v"]
    # With lambda=1 it is plain relevance order.
    relevance_only = maximal_marginal_relevance(
        query, [near_dup_1, near_dup_2, diverse], k=2, lambda_mult=1.0
    )
    assert {p.chunk_id for p in relevance_only} == {"d1", "d2"}


def test_mmr_keeps_candidates_without_embeddings_last() -> None:
    with_vec = cand("a", embedding=(1.0, 0.0))
    without = cand("n")
    picked = maximal_marginal_relevance((1.0, 0.0), [without, with_vec], k=2)
    assert [p.chunk_id for p in picked] == ["a", "n"]
    assert maximal_marginal_relevance((1.0, 0.0), [without], k=1) == [without]
    assert maximal_marginal_relevance((1.0, 0.0), [], k=3) == []


def test_bm25_rerank_orders_by_term_match() -> None:
    items = [
        make_candidate("shipping is fast", 0),
        make_candidate("refund policy refund window", 1),
    ]
    ranked = bm25_rerank("refund policy", items)
    assert [c.chunk_index for c in ranked] == [1, 0]
    assert ranked[0].score > ranked[1].score
    assert bm25_rerank("q", []) == []


def test_compress_keeps_matching_sentences_in_order() -> None:
    text = (
        "Intro sentence. Refunds take 5 days. Unrelated filler here. More filler text. "
        "Refund approval needs a receipt. Closing words."
    )
    out = compress(text, "refunds receipt", max_sentences=2, min_chars=0, window=0)
    assert out == "Refunds take 5 days. … Refund approval needs a receipt."
    # The sentence after each match is kept too (values often follow their labels).
    out = compress(text, "refunds receipt", max_sentences=2, min_chars=0)
    assert out == (
        "Refunds take 5 days. … Unrelated filler here. … Refund approval needs a receipt. … "
        "Closing words."
    )
    assert compress("Short. Text.", "refund", max_sentences=4, min_chars=0) == "Short. Text."
    # Short chunks are never compressed.
    assert compress(text, "refunds", max_sentences=1) == text
    # No overlap at all: content is returned unchanged.
    assert compress(text, "zebra", max_sentences=2, min_chars=0) == text


def test_compress_keeps_value_line_after_matching_label() -> None:
    rows = "\n".join(f"Metric {i}\n{i * 10} units" for i in range(12))
    table = f"Annual summary\nNet profit\nRs 212 crore\n{rows}"
    out = compress(table, "What was the net profit?", max_sentences=1, min_chars=0)
    assert "Net profit" in out
    assert "Rs 212 crore" in out


def test_lexical_groundedness() -> None:
    contexts = ["Refunds are available within thirty days of purchase."]
    assert lexical_groundedness("Refunds available within thirty days [1]", contexts) == 1.0
    partial = lexical_groundedness("Refunds are available on Mars always", contexts)
    assert 0 < partial < 1
    assert lexical_groundedness("Totally unrelated words", contexts) == 0.0
    assert lexical_groundedness("", contexts) == 1.0
