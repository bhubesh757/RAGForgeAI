# Evaluation and monitoring

## Evaluation studio

An evaluation dataset is a list of test cases. Each case has a question and optionally an
expected answer and the expected source documents. An evaluation run sends every case through a
flow or a pipeline and computes metrics such as hit rate, mean reciprocal rank, answer
similarity and groundedness. Runs can be compared side by side, and failed cases can be re-run.
With an LLM key an optional LLM judge adds faithfulness and relevance scores.

## Groundedness badge

Answers in the Playground and in public chat show a grounded badge. It is a lexical heuristic:
the share of the answer's content words that also appear in the retrieved sources. A score of
0.7 or more is "grounded", 0.4 or more is "partially grounded", anything lower is "not
grounded".

## Monitoring

The Monitoring dashboard shows requests, latency percentiles, error rates, token usage and
feedback for flows, the playground and deployments over the last hours or days, plus a list of
recent failures you can open in the run inspector.
