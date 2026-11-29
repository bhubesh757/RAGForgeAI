import { useState } from "react";

import { CredentialPicker } from "@/components/CredentialPicker";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import {
  CREDENTIAL_CONFIG_FIELD,
  KNOWLEDGE_BASE_CONFIG_FIELD,
  KNOWLEDGE_BASE_IDS_CONFIG_FIELD,
  LLM_MODEL_CONFIG_FIELD,
  LLM_PROVIDER_CONFIG_FIELD,
  MCP_SERVER_ID_CONFIG_FIELD,
  MCP_SERVER_IDS_CONFIG_FIELD,
  MCP_TOOL_CONFIG_FIELD,
} from "@/config/constants";
import type { FieldSpec } from "@/features/flow-builder/configSchema";
import type {
  KnowledgeBase,
  LlmProvider,
  McpServer,
  ProjectLlmProvider,
  Secret,
} from "@/types/api";

export interface ConfigFieldOptions {
  knowledgeBases: KnowledgeBase[];
  /** Project-aware providers (with `credential_source`) when available, else the global list. */
  llmProviders: (LlmProvider | ProjectLlmProvider)[];
  secrets?: Secret[];
  mcpServers?: McpServer[];
}

interface Choice {
  value: string;
  label: string;
}

/** Checkbox group for list-valued fields (multi-select enums, ID lists). */
function CheckboxList({
  id,
  label,
  choices,
  value,
  emptyText,
  onChange,
}: {
  id: string;
  label: string;
  choices: Choice[];
  value: unknown;
  emptyText: string;
  onChange: (value: string[]) => void;
}) {
  const selected = Array.isArray(value) ? value.map(String) : [];
  // Keep unknown IDs (e.g. deleted resources) visible so they can be unselected.
  const all = [
    ...choices,
    ...selected
      .filter((v) => !choices.some((c) => c.value === v))
      .map((v) => ({ value: v, label: `${v} (missing)` })),
  ];
  if (all.length === 0) return <p className="text-xs text-muted-foreground">{emptyText}</p>;
  return (
    <div
      id={id}
      role="group"
      aria-label={label}
      aria-describedby={`${id}-desc`}
      className="flex flex-col gap-1.5"
    >
      {all.map((choice) => (
        <label key={choice.value} className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={selected.includes(choice.value)}
            onChange={(e) =>
              onChange(
                e.target.checked
                  ? [...selected, choice.value]
                  : selected.filter((v) => v !== choice.value),
              )
            }
          />
          {choice.label}
        </label>
      ))}
    </div>
  );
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

/** One value per line; keeps the raw text locally so blank lines can be typed. */
function StringListField({
  common,
  value,
  onChange,
}: {
  common: { id: string; "aria-describedby": string; "aria-invalid": boolean | undefined };
  value: unknown;
  onChange: (value: string[]) => void;
}) {
  const [text, setText] = useState(() => (Array.isArray(value) ? value.join("\n") : ""));
  return (
    <Textarea
      {...common}
      rows={3}
      className="font-mono text-xs"
      placeholder="One value per line"
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        onChange(
          e.target.value
            .split("\n")
            .map((line) => line.trim())
            .filter((line) => line !== ""),
        );
      }}
    />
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
  const selectedProvider = options.llmProviders.find(
    (p) => p.id === config[LLM_PROVIDER_CONFIG_FIELD],
  );
  const selectedServer = options.mcpServers?.find(
    (server) => server.id === config[MCP_SERVER_ID_CONFIG_FIELD],
  );
  if (field.name === CREDENTIAL_CONFIG_FIELD) {
    control = (
      <CredentialPicker
        id={id}
        describedBy={describedBy}
        invalid={Boolean(error)}
        provider={selectedProvider}
        value={stringValue}
        secrets={options.secrets ?? []}
        onChange={(v) => onChange(v || undefined)}
      />
    );
  } else if (field.name === KNOWLEDGE_BASE_IDS_CONFIG_FIELD) {
    control = (
      <CheckboxList
        id={id}
        label={field.title}
        value={value}
        emptyText="No knowledge bases in this project yet."
        choices={options.knowledgeBases.map((kb) => ({ value: kb.id, label: kb.name }))}
        onChange={onChange}
      />
    );
  } else if (field.name === MCP_SERVER_IDS_CONFIG_FIELD) {
    control = (
      <CheckboxList
        id={id}
        label={field.title}
        value={value}
        emptyText="No MCP servers registered. Add one on the MCP page."
        choices={(options.mcpServers ?? []).map((server) => ({
          value: server.id,
          label: `${server.name} (${server.tools.length} tools)`,
        }))}
        onChange={onChange}
      />
    );
  } else if (field.name === MCP_SERVER_ID_CONFIG_FIELD && options.mcpServers) {
    control = (
      <Select
        {...common}
        value={stringValue}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Select an MCP server…</option>
        {options.mcpServers.map((server) => (
          <option key={server.id} value={server.id}>
            {server.name}
          </option>
        ))}
      </Select>
    );
  } else if (
    field.name === MCP_TOOL_CONFIG_FIELD &&
    selectedServer &&
    selectedServer.tools.length > 0
  ) {
    control = (
      <Select
        {...common}
        value={stringValue}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Select a tool…</option>
        {selectedServer.tools.map((tool) => (
          <option key={tool.name} value={tool.name}>
            {tool.name}
          </option>
        ))}
        {stringValue && !selectedServer.tools.some((tool) => tool.name === stringValue) ? (
          <option value={stringValue}>{stringValue} (not listed)</option>
        ) : null}
      </Select>
    );
  } else if (isSecret) {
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
          <option
            key={p.id}
            value={p.id}
            disabled={!p.configured && !config[CREDENTIAL_CONFIG_FIELD]}
          >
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
      case "multiEnum":
        control = (
          <CheckboxList
            id={id}
            label={field.title}
            value={value}
            emptyText="No options."
            choices={field.enumValues.map((v) => ({ value: v, label: v }))}
            onChange={onChange}
          />
        );
        break;
      case "stringList":
        control = <StringListField common={common} value={value} onChange={onChange} />;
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
