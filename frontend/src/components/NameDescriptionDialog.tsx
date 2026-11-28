import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { errorMessage } from "@/services/http";

interface NameDescriptionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (values: { name: string; description: string }) => void;
  /** Extra fields rendered below name/description. */
  children?: ReactNode;
}

/** Shared create dialog for named resources (projects, flows, knowledge bases). */
export function NameDescriptionDialog({
  open,
  onOpenChange,
  title,
  submitLabel,
  pending,
  error,
  onSubmit,
  children,
}: NameDescriptionDialogProps) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({ name: name.trim(), description: description.trim() });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={title}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="resource-name" label="Name">
          <Input
            id="resource-name"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
        </Field>
        <Field id="resource-description" label="Description">
          <Textarea
            id="resource-description"
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        {children}
        {error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending || name.trim() === ""}>
            {pending ? "Creating…" : submitLabel}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
