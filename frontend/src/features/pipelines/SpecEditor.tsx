import { useState, type ReactNode } from "react";

import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { clampSpecNumber, NUMBER_BOUNDS, type NumericKey } from "@/features/pipelines/specBounds";
import type { PipelineSpec, QueryStrategy, RerankMode, RetrievalMode } from "@/types/pipelines";

const QUERY_STRATEGIES: { value: QueryStrategy; label: string }[] = [
  { value: "none", label: "None (question as is)" },
  { value: "multi_query", label: "Multi-query" },
  { value: "hyde", label: "HyDE (hypothetical answer)" },
  { value: "decompose", label: "Decompose into sub-questions" },
];

const RETRIEVAL_MODES: { value: RetrievalMode; label: string }[] = [
  { value: "vector", label: "Vector (pgvector cosine)" },
  { value: "keyword", label: "Keyword (full-text)" },
  { value: "hybrid", label: "Hybrid (vector + keyword, RRF)" },
];

const RERANK_MODES: { value: RerankMode; label: string }[] = [
  { value: "none", label: "None" },
  { value: "bm25", label: "BM25" },
  { value: "llm", label: "LLM relevance scoring" },
];

function Toggle({
  id,
  label,
  checked,
  disabled,
  onChange,
  hint,
}: {
  id: string;
  label: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
  hint?: string;
}) {
  return (
    <div className="flex items-start gap-2">
      <input
        id={id}
        type="checkbox"
        className="mt-0.5 size-4 accent-[var(--primary)]"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        aria-describedby={hint ? `${id}-desc` : undefined}
      />
      <div className="flex flex-col">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        {hint ? (
          <span id={`${id}-desc`} className="text-xs text-muted-foreground">
            {hint}
          </span>
        ) : null}
      </div>
    </div>
  );
}

/** Number input that accepts free typing and commits in-range values (clamped on blur). */
function NumberField({
  id,
  label,
  value,
  bounds,
  disabled,
  onCommit,
}: {
  id: string;
  label: string;
  value: number;
  bounds: { min: number; max: number; step: number };
  disabled: boolean;
  onCommit: (value: number) => void;
}) {
  const [text, setText] = useState(String(value));
  const [synced, setSynced] = useState(value);
  if (synced !== value) {
    // The spec changed from outside (preset, AI, saved pipeline): show the new value.
    setSynced(value);
    if (Number(text) !== value) setText(String(value));
  }
  const parsed = Number(text);
  const invalid =
    text.trim() === "" || Number.isNaN(parsed) || parsed < bounds.min || parsed > bounds.max;
  return (
    <Field id={id} label={label} error={invalid ? `${bounds.min} – ${bounds.max}` : null}>
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        min={bounds.min}
        max={bounds.max}
        step={bounds.step}
        value={text}
        disabled={disabled}
        aria-invalid={invalid}
        aria-describedby={invalid ? `${id}-desc` : undefined}
        onChange={(e) => {
          setText(e.target.value);
          const next = Number(e.target.value);
          if (e.target.value.trim() !== "" && next >= bounds.min && next <= bounds.max)
            onCommit(next);
        }}
        onBlur={() => {
          const clamped =
            Number.isNaN(parsed) || text.trim() === ""
              ? value
              : Math.min(bounds.max, Math.max(bounds.min, parsed));
          setText(String(clamped));
          if (clamped !== value) onCommit(clamped);
        }}
      />
    </Field>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-3 rounded-md border border-border p-3">
      <legend className="px-1 text-xs font-semibold text-muted-foreground uppercase">
        {title}
      </legend>
      {children}
    </fieldset>
  );
}

interface SpecEditorProps {
  spec: PipelineSpec;
  disabled?: boolean;
  onChange: (spec: PipelineSpec) => void;
}

/** Form for every `PipelineSpec` knob. */
export function SpecEditor({ spec, disabled = false, onChange }: SpecEditorProps) {
  const set = <K extends keyof PipelineSpec>(key: K, value: PipelineSpec[K]) =>
    onChange({ ...spec, [key]: value });

  const numberInput = (key: NumericKey, label: string) => (
    <NumberField
      key={key}
      id={`spec-${key}`}
      label={label}
      value={spec[key]}
      bounds={NUMBER_BOUNDS[key]}
      disabled={disabled}
      onCommit={(value) => set(key, clampSpecNumber(key, value))}
    />
  );

  return (
    <div className="flex flex-col gap-3">
      <Group title="Query">
        <Field id="spec-query_strategy" label="Query strategy">
          <Select
            id="spec-query_strategy"
            value={spec.query_strategy}
            disabled={disabled}
            onChange={(e) => set("query_strategy", e.target.value as QueryStrategy)}
          >
            {QUERY_STRATEGIES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </Field>
        {spec.query_strategy === "multi_query" || spec.query_strategy === "decompose"
          ? numberInput("num_queries", "Number of queries")
          : null}
      </Group>

      <Group title="Retrieval">
        <Field id="spec-retrieval" label="Retrieval mode">
          <Select
            id="spec-retrieval"
            value={spec.retrieval}
            disabled={disabled}
            onChange={(e) => set("retrieval", e.target.value as RetrievalMode)}
          >
            {RETRIEVAL_MODES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          {numberInput("candidate_k", "Candidates")}
          {numberInput("top_k", "Top k")}
          {numberInput("score_threshold", "Min score")}
          {numberInput("rrf_k", "RRF k")}
        </div>
        <Toggle
          id="spec-mmr"
          label="MMR diversification"
          checked={spec.mmr}
          disabled={disabled}
          onChange={(v) => set("mmr", v)}
        />
        {spec.mmr ? (
          <Field
            id="spec-mmr_lambda"
            label={`MMR λ: ${spec.mmr_lambda.toFixed(2)}`}
            hint="1 = pure relevance, 0 = maximum diversity"
          >
            <input
              id="spec-mmr_lambda"
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={spec.mmr_lambda}
              disabled={disabled}
              aria-describedby="spec-mmr_lambda-desc"
              className="accent-[var(--primary)]"
              onChange={(e) =>
                set("mmr_lambda", clampSpecNumber("mmr_lambda", Number(e.target.value)))
              }
            />
          </Field>
        ) : null}
        <Field id="spec-rerank" label="Rerank">
          <Select
            id="spec-rerank"
            value={spec.rerank}
            disabled={disabled}
            onChange={(e) => set("rerank", e.target.value as RerankMode)}
          >
            {RERANK_MODES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
        </Field>
      </Group>

      <Group title="Corrective & post-processing">
        <Toggle
          id="spec-grade_documents"
          label="Grade documents (corrective RAG)"
          hint="Too few relevant chunks → rewrite the query and search again."
          checked={spec.grade_documents}
          disabled={disabled}
          onChange={(v) => set("grade_documents", v)}
        />
        {spec.grade_documents ? (
          <div className="grid grid-cols-2 gap-2">
            {numberInput("max_rewrites", "Max rewrites")}
            {numberInput("min_relevant", "Min relevant")}
          </div>
        ) : null}
        <Toggle
          id="spec-compress_context"
          label="Compress context"
          checked={spec.compress_context}
          disabled={disabled}
          onChange={(v) => set("compress_context", v)}
        />
        <Toggle
          id="spec-self_check"
          label="Groundedness self-check"
          checked={spec.self_check}
          disabled={disabled}
          onChange={(v) => set("self_check", v)}
        />
      </Group>

      <Group title="Generation">
        <Field id="spec-system_prompt" label="System prompt">
          <Textarea
            id="spec-system_prompt"
            rows={4}
            maxLength={4000}
            value={spec.system_prompt}
            disabled={disabled}
            onChange={(e) => set("system_prompt", e.target.value)}
          />
        </Field>
        <Field
          id="spec-model"
          label="Model (optional)"
          hint="Empty = automatic (Gemini when a key exists)."
        >
          <Input
            id="spec-model"
            value={spec.model ?? ""}
            placeholder="automatic"
            disabled={disabled}
            aria-describedby="spec-model-desc"
            onChange={(e) => set("model", e.target.value.trim() === "" ? null : e.target.value)}
          />
        </Field>
        {numberInput("max_tokens", "Max tokens")}
      </Group>
    </div>
  );
}
