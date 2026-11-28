# ADR 0004 — pgvector storage and provider strategy

Status: accepted (2026-11-28)

- `chunks.embedding` is a dimension-less `vector` column; each knowledge base fixes provider/model/dimension at
  creation, and all searches filter by `knowledge_base_id`, so dimensions never mix. Search uses exact cosine
  distance (`<=>`); ANN (HNSW per-dimension partial index) is deferred until KBs are large.
- Embeddings: `local-hash` (deterministic feature hashing, labeled *local demo*) works offline and in tests;
  `openai` (OpenAI-compatible endpoint) is the real provider when `RAGFORGE_OPENAI_API_KEY` is set.
- LLM: `anthropic` (Claude via the official SDK) when `RAGFORGE_ANTHROPIC_API_KEY` is set; `local-extractive`
  is a clearly labeled *local demo* provider that composes an answer from the top cited chunks without a model,
  so the full slice can be verified without credentials. The UI labels local demo providers explicitly.
