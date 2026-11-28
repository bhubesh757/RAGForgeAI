import { Trash2 } from "lucide-react";
import { useMemo } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ConfigField, type ConfigFieldOptions } from "@/features/flow-builder/ConfigField";
import { fieldsFromSchema, validateField } from "@/features/flow-builder/configSchema";
import type { EditorNode } from "@/features/flow-builder/types";
import type { NodeDefinition, ValidationIssue } from "@/types/api";

interface NodeConfigPanelProps {
  node: EditorNode;
  definition: NodeDefinition | undefined;
  issues: ValidationIssue[];
  options: ConfigFieldOptions;
  onConfigChange: (field: string, value: unknown) => void;
  onLabelChange: (label: string) => void;
  onRemove: () => void;
}

/** Inspector for the selected node: label, schema-driven config, ports and issues. */
export function NodeConfigPanel({
  node,
  definition,
  issues,
  options,
  onConfigChange,
  onLabelChange,
  onRemove,
}: NodeConfigPanelProps) {
  const fields = useMemo(
    () => (definition ? fieldsFromSchema(definition.config_schema) : []),
    [definition],
  );
  const serverFieldErrors = new Map(
    issues.filter((i) => i.field).map((i) => [i.field as string, i.message]),
  );
  const generalIssues = issues.filter((i) => !i.field);
  const idPrefix = `cfg-${node.id}`;

  return (
    <aside aria-label="Node configuration" className="flex h-full flex-col overflow-hidden">
      <div className="flex items-start justify-between gap-2 border-b border-border p-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold">
            {definition?.display_name ?? node.data.nodeType}
          </h2>
          <p className="font-mono text-xs text-muted-foreground">
            {node.id} · {node.data.nodeType}
            {definition ? ` v${definition.version}` : ""}
          </p>
        </div>
        <Button variant="ghost" size="icon" onClick={onRemove} aria-label="Delete node">
          <Trash2 />
        </Button>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-3">
        {definition?.description ? (
          <p className="text-sm text-muted-foreground">{definition.description}</p>
        ) : null}

        {generalIssues.length > 0 ? (
          <ul
            role="alert"
            className="space-y-1 rounded-md border border-danger/40 bg-danger/5 p-2 text-xs"
          >
            {generalIssues.map((issue, i) => (
              <li
                key={`${issue.code}-${i}`}
                className={issue.severity === "error" ? "text-danger" : "text-warning"}
              >
                {issue.message}
              </li>
            ))}
          </ul>
        ) : null}

        <Field
          id={`${idPrefix}-label`}
          label="Label"
          hint="Display name on the canvas (layout only)."
        >
          <Input
            id={`${idPrefix}-label`}
            aria-describedby={`${idPrefix}-label-desc`}
            value={node.data.label}
            placeholder={definition?.display_name}
            onChange={(e) => onLabelChange(e.target.value)}
          />
        </Field>

        {fields.length === 0 ? (
          <p className="text-sm text-muted-foreground">This node has no configuration.</p>
        ) : null}
        {fields.map((field) => {
          const value = node.data.config[field.name];
          const error = validateField(field, value) ?? serverFieldErrors.get(field.name) ?? null;
          return (
            <ConfigField
              key={`${node.id}-${field.name}`}
              idPrefix={idPrefix}
              field={field}
              value={value}
              error={error}
              config={node.data.config}
              options={options}
              isSecret={definition?.secret_config_fields.includes(field.name) ?? false}
              onChange={(v) => onConfigChange(field.name, v)}
            />
          );
        })}

        {definition ? (
          <div className="space-y-2 border-t border-border pt-3 text-xs">
            <h3 className="font-semibold">Ports</h3>
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
              {definition.inputs.map((p) => (
                <div key={`in-${p.name}`} className="contents">
                  <dt className="text-muted-foreground">in · {p.label}</dt>
                  <dd className="font-mono">
                    {p.type}
                    {p.required ? "" : " (optional)"}
                  </dd>
                </div>
              ))}
              {definition.outputs.map((p) => (
                <div key={`out-${p.name}`} className="contents">
                  <dt className="text-muted-foreground">out · {p.label}</dt>
                  <dd className="font-mono">{p.type}</dd>
                </div>
              ))}
            </dl>
          </div>
        ) : null}
      </div>
    </aside>
  );
}
