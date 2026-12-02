# Flows and nodes

The flow builder is a canvas where you connect nodes into a graph. A typical RAG Q&A flow is:
Input, then Knowledge Base and Retriever, then Prompt Template, then LLM, then Output.

## Important nodes

- **Input** receives a value when the flow runs, for example the user's question.
- **Retriever** finds the chunks most similar to the query; `top_k` controls how many.
- **Prompt Template** combines the question and the retrieved sources. It may use the
  variables `{question}`, `{context}` and `{history}`; `{history}` holds the earlier turns of a
  chat conversation.
- **LLM** generates the answer and maps `[n]` markers to citations.
- **Agent** and **Router** nodes let a model call tools or pick a specialist branch.
- **MCP tool** nodes call tools exposed by a Model Context Protocol server.

Flows are versioned. Saving a version snapshots the graph; deployments always run a pinned
version, so editing the draft never changes what users see until you publish again. Every run is
traced, and the run inspector shows each node's inputs, outputs, logs and timing.
