# Code pipelines (LangGraph)

Status: v0.3.0. Related: [`README.md`](../README.md) · [`CHANGELOG.md`](../CHANGELOG.md) ·
plan and contracts in [`docs/v0.3-plan.md`](v0.3-plan.md).

A code pipeline is a RAG recipe written as data: a `PipelineSpec` lists which retrieval techniques to use. The
server compiles the spec into a LangGraph `StateGraph`, runs it with per-stage tracing, and exposes the compiled
topology so the Pipeline Studio can draw the exact graph that runs. The same spec can be exported as a standalone
Python script.

## Techniques

Each technique is a spec option. Stages appear in the graph only when the option is enabled.

- **Similarity search (`retrieval: vector`).** Embeds the question and takes the top-k nearest chunks by cosine
  distance in pgvector. The default and the cheapest option. Good when questions are phrased like the documents.
- **Keyword search (`retrieval: keyword`).** PostgreSQL full-text search (`ts_rank_cd`). Matches exact terms such as
  product codes, names, error strings and numbers, which embeddings can blur.
- **Hybrid search with reciprocal rank fusion (`retrieval: hybrid`, `rrf_k`).** Runs vector and keyword search in
  parallel and merges the two ranked lists by rank position (RRF), not by raw score, which makes the scores
  comparable. Use it when either exact terms or meaning can carry the answer.
- **MMR (`mmr`, `mmr_lambda`).** Maximal marginal relevance re-selects candidates so each new chunk is relevant to
  the question and different from chunks already chosen. Use it when results repeat the same paragraph.
- **Multi-query (`query_strategy: multi_query`, `num_queries`).** The LLM writes several rephrasings of the
  question; each is searched and the results are fused. Helps when users and documents use different vocabulary.
- **HyDE (`query_strategy: hyde`).** The LLM drafts a hypothetical answer and that text is embedded instead of the
  question. Answers look like passages, so this often finds better matches for short or abstract questions.
- **Query decomposition (`query_strategy: decompose`).** The LLM splits a compound question into sub-questions that
  are retrieved separately. Use it for questions with several parts ("compare X and Y, and tell me the deadline").
- **Reranking (`rerank: bm25` or `llm`).** A second ordering of the fused candidates. BM25 is lexical and free. The
  LLM option scores up to 12 candidates from 0 to 10 for relevance, using one extra model call. Use it when
  the first ranking puts plausible but off-target chunks at the top.
- **Corrective RAG (`grade_documents`, `max_rewrites`, `min_relevant`).** The LLM grades each candidate for
  relevance. If fewer than `min_relevant` chunks pass, the query is rewritten and retrieval runs again, up to
  `max_rewrites` times. Use it when a wrong answer is worse than a "not found" answer.
- **Contextual compression (`compress_context`).** Keeps only the sentences of each chunk that match the question,
  so the model sees less noise and the prompt is shorter.
- **Groundedness self-check (`self_check`).** After the answer is written, it is scored for groundedness against
  the sources (a lexical score with an LLM check). The result carries the score and a `grounded` flag; the answer is
  not rewritten automatically.

## Presets

| Preset (`id`) | Techniques | Key spec settings |
|---|---|---|
| Naive similarity RAG (`naive-similarity`) | similarity search | defaults |
| Hybrid search + RRF (`hybrid-rrf`) | similarity, keyword, RRF | `retrieval: hybrid`, `rerank: bm25` |
| Multi-query + MMR (`multi-query-mmr`) | multi-query, similarity, RRF, MMR | `query_strategy: multi_query`, `mmr: true` |
| HyDE (`hyde`) | HyDE, similarity | `query_strategy: hyde` |
| Corrective RAG (CRAG) (`corrective-rag`) | hybrid, RRF, LLM rerank, grading, rewrite loop | `retrieval: hybrid`, `rerank: llm`, `grade_documents: true`, `max_rewrites: 1` |
| Advanced: everything on (`advanced-self-rag`) | multi-query, hybrid, RRF, MMR, BM25, grading, compression, self-check | all of the above except HyDE; `compress_context: true`, `self_check: true` |

Presets are returned by `GET /api/v1/pipeline-presets`. Start from one in the Studio and change the knobs.

## The full "advanced" graph

This is the graph for `advanced-self-rag`. Without the optional stages the graph is shorter; the Studio draws
whatever the spec compiles to.

```mermaid
flowchart TD
    START([START]) --> analyze_query
    analyze_query --> expand_query
    expand_query --> retrieve_vector
    expand_query --> retrieve_keyword
    retrieve_vector --> fuse_rrf
    retrieve_keyword --> fuse_rrf
    fuse_rrf --> mmr
    mmr --> rerank
    rerank --> grade_documents
    grade_documents -- continue --> compress_context
    grade_documents -- rewrite --> rewrite_query
    rewrite_query --> retrieve_vector
    rewrite_query --> retrieve_keyword
    compress_context --> generate
    generate --> self_check
    self_check --> END([END])
```

The rewrite loop goes back to the retrievers, not to query expansion, so the rewritten question is searched
directly. `max_rewrites` bounds the loop.

## Live stream events

`POST /api/v1/projects/{project_id}/pipeline-runs/stream` takes the same body as the non-streaming run and returns
Server-Sent Events. Each event's name is its `type`, and the data is the same JSON:

```text
event: node_started
data: {"type": "node_started", "node": "retrieve_vector"}

event: node_finished
data: {"type": "node_finished", "node": "retrieve_vector", "duration_ms": 412.7, "summary": {...}}

event: node_failed
data: {"type": "node_failed", "node": "grade_documents", "error": "TimeoutError"}

event: result
data: {"answer": "...", "trace": [...], ...}

event: error
data: {"code": "...", "message": "..."}
```

`node_started` and `node_finished` arrive once per stage execution, so a rewrite loop shows the same stages more than
once. The Studio uses them to light up the graph. The stream ends with either `result` (a `PipelineRunResult`) or
`error`.

## Export as a Python script

The compile response (`POST /api/v1/pipelines/compile`) includes the generated Python as `code`, and the Studio offers
it as a single downloadable file. The script embeds the same technique implementations the server uses, indexes
a local folder of `.txt` and `.md` files in memory, and calls Gemini over REST.

```bash
pip install langgraph httpx
export GEMINI_API_KEY=...          # read from the environment; never paste the key into the file
python my_pipeline.py ./docs "What is the refund policy?"
```

Notes:

- The script uses `GEMINI_MODEL` (default `gemini-3.1-flash-lite`) and `GEMINI_EMBED_MODEL` if you set them.
- It does not talk to your RAGForge project or database. It is a self-contained copy of the pipeline.
- The first argument is a folder of `.txt` or `.md` files; the second is the question.

## Deploy as an API

1. **Save.** Save the pipeline in the Studio (`POST /api/v1/projects/{project_id}/pipelines`). Give it a knowledge
   base, or leave it empty and pass one per run.
2. **Deploy.** The Studio's deploy action calls `POST /api/v1/projects/{project_id}/pipelines/{pipeline_id}/flow`.
   That creates a flow `Input(question) → Knowledge base → rag.code_pipeline → Output(answer)` and saves version 1
   when the flow is valid. Create a deployment for that flow version on the Deployments page.
3. **Invoke.** Call the deployment with a project API key (scope `invoke`):

   ```bash
   curl -sS -X POST "$API/api/v1/public/deployments/$SLUG/invoke" \
     -H "Authorization: Bearer $RAGFORGE_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"inputs": {"<input-name>": "What is the refund policy?"}}'
   ```

   `$SLUG`, `$RAGFORGE_API_KEY` and `<input-name>` are placeholders: the slug comes from the deployment, the key is
   shown once when created, and `<input-name>` is the name of the flow's Input node.

   The deployed pipeline uses the project's automatic LLM choice (personal key, project secret, built-in Gemini,
   then local demo).

## Safety

- **Generated code is never executed on the server.** The AI code generator and the export produce Python text
  only. The server checks that the text compiles; it never imports or runs it.
- **Secrets never go to the AI.** Prompts and Copilot messages contain names, descriptions and graph structure.
  Secret values stay in the encrypted secret store and are referenced by name. The Copilot's `create_secret`
  proposal takes a name and description only; the value is entered on the Secrets page.
- **Copilot actions need Apply.** Every proposal (create flow, pipeline, knowledge base, deployment, secret, or
  navigate) is shown to you first. Nothing is created or changed until you click *Apply*.
- **Exported scripts contain no keys.** They read `GEMINI_API_KEY` from the environment.
