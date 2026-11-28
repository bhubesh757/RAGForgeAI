import { useState } from "react";

import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import {
  KNOWLEDGE_BASE_CONFIG_FIELD,
  LLM_MODEL_CONFIG_FIELD,
  LLM_PROVIDER_CONFIG_FIELD,
} from "@/config/constants";
import type { FieldSpec } from "@/features/flow-builder/configSchema";
import type { KnowledgeBase, LlmProvider } from "@/types/api";

export interface ConfigFieldOptions {
  knowledgeBases: KnowledgeBase[];
  llmProviders: LlmProvider[];
}

interface ConfigFieldProps {
  idPrefix: string;
  field: FieldSpec;
  value: unknown;
  error: string | null;
  /** Full node config (some pickers depend on sibling fields). */
  config: Record<string, unknown>;
  options: ConfigFieldOptions;
  isSecret: boolean;
  onChange: (value: unknown) => void;
}

function JsonField({
  id,
  value,
  onChange,
  describedBy,
}: {
  id: string;
  value: unknown;
  onChange: (value: unknown) => void;
  describedBy: string;
}) {
  const [text, setText] = useState(() =>
    value === undefined ? "" : JSON.stringify(value, null, 2),
  );
  const [parseError, setParseError] = useState<string | null>(null);
  return (
    <>
      <Textarea
        id={id}
        aria-describedby={describedBy}
        aria-invalid={parseError ? true : undefined}
        className="font-mono text-xs"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          if (e.target.value.trim() === "") {
            setParseError(null);
            onChange(undefined);
            return;
          }
          try {
            onChange(JSON.parse(e.target.value));
            setParseError(null);
          } catch {
            setParseError("Invalid JSON");
          }
        }}
      />
      {parseError ? <p className="text-xs text-danger">{parseError}</p> : null}
    </>
  );
}

/** Renders one config field from its schema spec, with data-backed pickers where known. */
export function ConfigField({
  idPrefix,
  field,
  value,
  error,
  config,
  options,
  isSecret,
  onChange,
}: ConfigFieldProps) {
  const id = `${idPrefix}-${field.name}`;
  const describedBy = `${id}-desc`;
  const common = { id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined };
  const label = `${field.title}${field.required ? " *" : ""}`;
  const hint = field.description || undefined;
  const numberValue = typeof value === "number" ? String(value) : "";
  const stringValue = typeof value === "string" ? value : "";

  const parseNumber = (raw: string) => {
    if (raw.trim() === "") return field.nullable || !field.required ? undefined : Number.NaN;
    return Number(raw);
  };

  let control;
  if (isSecret) {
    control = (
      <p className="rounded-md border border-dashed border-border p-2 text-xs text-muted-foreground">
        Secret field: configure it on the server. Raw secret values are never stored in flows.
      </p>
    );
  } else if (field.name === KNOWLEDGE_BASE_CONFIG_FIELD) {
    control = (
      <Select
        {...common}
        value={stringValue}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Select a knowledge base…</option>
        {options.knowledgeBases.map((kb) => (
          <option key={kb.id} value={kb.id}>
            {kb.name}
          </option>
        ))}
      </Select>
    );
  } else if (field.name === LLM_PROVIDER_CONFIG_FIELD && options.llmProviders.length > 0) {
    control = (
      <Select
        {...common}
        value={stringValue}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Server default</option>
        {options.llmProviders.map((p) => (
          <option key={p.id} value={p.id} disabled={!p.configured}>
            {p.display_name}
            {p.local_demo ? " (local demo)" : ""}
            {p.configured ? "" : " (not configured)"}
          </option>
        ))}
      </Select>
    );
  } else if (field.name === LLM_MODEL_CONFIG_FIELD && options.llmProviders.length > 0) {
    const provider = options.llmProviders.find((p) => p.id === config[LLM_PROVIDER_CONFIG_FIELD]);
    control = provider ? (
      <Select
        {...common}
        value={stringValue}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Default ({provider.default_model})</option>
        {provider.models.map((model) => (
          <option key={model} value={model}>
            {model}
          </option>
        ))}
      </Select>
    ) : (
      <Input
        {...common}
        value={stringValue}
        placeholder="Provider default"
        onChange={(e) => onChange(e.target.value || undefined)}
      />
    );
  } else {
    switch (field.kind) {
      case "enum":
        control = (
          <Select
            {...common}
            value={stringValue}
            onChange={(e) => onChange(e.target.value || undefined)}
          >
            {field.required && !field.nullable ? null : <option value="">—</option>}
            {field.enumValues.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </Select>
        );
        break;
      case "boolean":
        control = (
          <input
            {...common}
            type="checkbox"
            className="size-4 accent-primary"
            checked={value === true}
            onChange={(e) => onChange(e.target.checked)}
          />
        );
        break;
      case "integer":
      case "number":
        control = (
          <Input
            {...common}
            type="number"
            inputMode="decimal"
            step={field.kind === "integer" ? 1 : "any"}
            min={field.minimum}
            max={field.maximum}
            value={numberValue}
            onChange={(e) => onChange(parseNumber(e.target.value))}
          />
        );
        break;
      case "text":
        control = (
          <Textarea
            {...common}
            rows={4}
            value={stringValue}
            onChange={(e) => onChange(e.target.value)}
          />
        );
        break;
      case "string":
        control = (
          <Input {...common} value={stringValue} onChange={(e) => onChange(e.target.value)} />
        );
        break;
      case "json":
        control = <JsonField id={id} describedBy={describedBy} value={value} onChange={onChange} />;
        break;
    }
  }

  return (
    <Field id={id} label={label} hint={hint} error={error}>
      {control}
    </Field>
  );
}
