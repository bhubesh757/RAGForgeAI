# ADR 0003 — Custom DAG runtime (no LangGraph in MVP)

Status: accepted (2026-11-28)

Decision: a small typed DAG executor (topological order, per-node timeout/retry, branch skipping via inactive
output ports, cancellation) persisting NodeRun + RunEvent rows. LangGraph adds no value for the MVP node set and
would duplicate tracing. Cycles are rejected by validation. Parallel branches execute sequentially in MVP.
