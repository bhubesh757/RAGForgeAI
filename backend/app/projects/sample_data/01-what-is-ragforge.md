# What is RAGForge?

RAGForge is a workbench for building, testing and shipping retrieval-augmented generation (RAG)
assistants. You upload documents or import a website into a knowledge base, design how questions
are answered in a visual flow builder or as a code pipeline, measure quality in the Evaluation
studio, watch traffic in Monitoring, and publish the result as an API or a chat page you can put
on your own website.

## Main building blocks

- **Projects** group everything: knowledge bases, flows, pipelines, evaluations and deployments.
- **Knowledge bases** hold documents, their chunks and the embeddings used for search.
- **Flows** are visual graphs of nodes such as Input, Retriever, Prompt Template, LLM and Output.
- **Code pipelines** are LangGraph pipelines with presets such as hybrid retrieval and reranking.
- **Deployments** publish a pinned flow version behind an API key or a public chat link.

## Demo mode

Without an LLM key RAGForge runs in local demo mode. Embeddings use a local hashing model and
answers are extractive: the demo model quotes the most relevant sources with numbered citations
instead of writing new text. Add a Gemini key under Account, My API keys, to get generated answers.
