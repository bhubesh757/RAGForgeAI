"""Code-defined RAG pipelines compiled to LangGraph state graphs.

A :class:`~app.pipelines.spec.PipelineSpec` chooses retrieval techniques (similarity,
keyword/BM25, hybrid + reciprocal rank fusion, MMR, multi-query, HyDE, reranking,
corrective grading with query rewrites, context compression and a groundedness check);
:mod:`app.pipelines.graph` compiles it into a LangGraph ``StateGraph`` whose topology is
served to the frontend so the code renders as a flow.
"""
