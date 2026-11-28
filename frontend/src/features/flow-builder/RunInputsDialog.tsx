import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/input";
import type { EditorNode } from "@/features/flow-builder/types";

interface RunInputsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  inputNodes: EditorNode[];
  pending: boolean;
  onSubmit: (inputs: Record<string, string>) => void;
}

function initialValue(node: EditorNode): string {
  const value = node.data.config.default_value;
  return typeof value === "string" ? value : "";
}

/** Collects a value for every Input node before starting a run. */
export function RunInputsDialog({
  open,
  onOpenChange,
  inputNodes,
  pending,
  onSubmit,
}: RunInputsDialogProps) {
  const [values, setValues] = useState<Record<string, string>>({});

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const inputs: Record<string, string> = {};
    for (const node of inputNodes) inputs[node.id] = values[node.id] ?? initialValue(node);
    onSubmit(inputs);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Run flow"
      description="Provide a value for each Input node."
    >
      <form onSubmit={submit} className="space-y-4">
        {inputNodes.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            This flow has no Input nodes; it will run without inputs.
          </p>
        ) : null}
        {inputNodes.map((node) => {
          const name = typeof node.data.config.name === "string" ? node.data.config.name : "";
          const id = `run-input-${node.id}`;
          return (
            <Field
              key={node.id}
              id={id}
              label={node.data.label || name || node.id}
              hint={`Input node ${node.id}`}
            >
              <Textarea
                id={id}
                aria-describedby={`${id}-desc`}
                rows={3}
                value={values[node.id] ?? initialValue(node)}
                onChange={(e) => setValues((v) => ({ ...v, [node.id]: e.target.value }))}
              />
            </Field>
          );
        })}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending}>
            {pending ? "Starting…" : "Start run"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
