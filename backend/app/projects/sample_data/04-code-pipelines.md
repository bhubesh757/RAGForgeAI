# Code pipelines

A code pipeline is a retrieval pipeline described as a LangGraph graph instead of a visual flow.
Pipeline Studio shows the graph live while you edit the specification. Presets cover common
techniques: plain vector search, hybrid retrieval that mixes vector and keyword (BM25) search,
reranking, query rewriting and multi-query retrieval.

You can run a pipeline against a knowledge base, export it as a standalone Python file, or
deploy it as a flow so it can be published like any other flow. Pipelines run inside the
RAGForge runtime with the same tracing and limits as flows; no user code is executed in the API
process.
