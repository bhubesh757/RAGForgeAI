import { KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { LLM_KEY_PROVIDERS } from "@/config/constants";
import { useCreateLlmKey, useDeleteLlmKey, useLlmKeys, useUpdateLlmKey } from "@/hooks/useLlmKeys";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { LlmKey, LlmKeyProvider } from "@/types/api";

const PROVIDER_LABELS: Record<string, string> = Object.fromEntries(
  LLM_KEY_PROVIDERS.map((p) => [p.id, p.label]),
);

function KeyDialog({
  open,
  onOpenChange,
  llmKey,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** When set, edits this key (provider fixed, new key optional). */
  llmKey: LlmKey | null;
}) {
  const create = useCreateLlmKey();
  const update = useUpdateLlmKey();
  const mutation = llmKey ? update : create;
  const [provider, setProvider] = useState<LlmKeyProvider>(llmKey?.provider ?? "gemini");
  const [label, setLabel] = useState(llmKey?.label ?? "");
  const [apiKey, setApiKey] = useState("");
  const [isDefault, setIsDefault] = useState(llmKey?.is_default ?? false);
  const canSubmit = label.trim() !== "" && (llmKey !== null || apiKey !== "");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    const done = { onSuccess: () => onOpenChange(false) };
    if (llmKey) {
      update.mutate(
        {
          id: llmKey.id,
          input: {
            ...(label.trim() !== llmKey.label ? { label: label.trim() } : {}),
            ...(apiKey ? { api_key: apiKey } : {}),
            ...(isDefault !== llmKey.is_default ? { is_default: isDefault } : {}),
          },
        },
        done,
      );
    } else {
      create.mutate(
        { provider, label: label.trim(), api_key: apiKey, is_default: isDefault },
        done,
      );
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={llmKey ? `Edit ${llmKey.label}` : "Add an LLM API key"}
      description="Keys are encrypted at rest, visible only to you, and never shown again after saving."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          id="llm-key-provider"
          label="Provider"
          hint={llmKey ? "The provider cannot be changed." : undefined}
        >
          <Select
            id="llm-key-provider"
            aria-describedby="llm-key-provider-desc"
            disabled={llmKey !== null}
            value={provider}
            onChange={(e) => setProvider(e.target.value as LlmKeyProvider)}
          >
            {LLM_KEY_PROVIDERS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="llm-key-label" label="Label" hint="e.g. “Personal” or “Team billing”.">
          <Input
            id="llm-key-label"
            aria-describedby="llm-key-label-desc"
            required
            maxLength={100}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            autoFocus
          />
        </Field>
        <Field
          id="llm-key-value"
          label={llmKey ? "New API key" : "API key"}
          hint={llmKey ? "Leave blank to keep the current key." : "Write-only."}
        >
          <Input
            id="llm-key-value"
            aria-describedby="llm-key-value-desc"
            type="password"
            autoComplete="off"
            required={!llmKey}
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
          />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={isDefault}
            onChange={(e) => setIsDefault(e.target.checked)}
          />
          Use as my default {PROVIDER_LABELS[provider]} key
        </label>
        {mutation.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(mutation.error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={mutation.isPending || !canSubmit}>
            {mutation.isPending ? "Saving…" : llmKey ? "Save changes" : "Add key"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** The signed-in user's own LLM provider keys, used instead of (or alongside) the built-in model. */
export function AccountApiKeysPage() {
  const keys = useLlmKeys();
  const remove = useDeleteLlmKey();
  const [dialog, setDialog] = useState<{ key: LlmKey | null } | null>(null);
  const [deleting, setDeleting] = useState<LlmKey | null>(null);

  const addButton = (
    <Button onClick={() => setDialog({ key: null })}>
      <Plus /> Add key
    </Button>
  );

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl p-4 sm:p-6">
        <PageHeader
          title="My API keys"
          description="Bring your own Gemini, Anthropic or OpenAI key. Your default key for a provider is used automatically; otherwise RAGForge's built-in Gemini is used when available."
          actions={addButton}
        />
        {keys.isLoading ? <LoadingState label="Loading your API keys" /> : null}
        {keys.error ? <ErrorState error={keys.error} onRetry={() => void keys.refetch()} /> : null}
        {keys.data?.length === 0 ? (
          <EmptyState
            icon={<KeyRound />}
            title="No personal keys yet"
            description="You can use the built-in Gemini model without a key, or add your own key to use your provider account and models."
            action={addButton}
          />
        ) : null}
        {keys.data && keys.data.length > 0 ? (
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr className="border-b border-border">
                  <th className="px-4 py-2 font-medium">Provider</th>
                  <th className="px-4 py-2 font-medium">Label</th>
                  <th className="px-4 py-2 font-medium">Key</th>
                  <th className="px-4 py-2 font-medium">Last used</th>
                  <th className="px-4 py-2">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {keys.data.map((key) => (
                  <tr key={key.id} className="border-b border-border last:border-0">
                    <td className="px-4 py-2">{PROVIDER_LABELS[key.provider] ?? key.provider}</td>
                    <td className="px-4 py-2 font-medium">
                      <span className="flex items-center gap-2">
                        {key.label}
                        {key.is_default ? <Badge tone="info">default</Badge> : null}
                      </span>
                    </td>
                    <td className="px-4 py-2 font-mono text-xs text-muted-foreground">
                      {key.preview || "••••••••"}
                    </td>
                    <td className="px-4 py-2 text-xs text-muted-foreground">
                      {key.last_used_at ? formatDateTime(key.last_used_at) : "Never"}
                    </td>
                    <td className="px-4 py-2">
                      <div className="flex justify-end gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Edit key ${key.label}`}
                          onClick={() => setDialog({ key })}
                        >
                          <Pencil />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete key ${key.label}`}
                          onClick={() => {
                            remove.reset();
                            setDeleting(key);
                          }}
                        >
                          <Trash2 />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        ) : null}
      </div>

      {dialog ? (
        <KeyDialog
          key={dialog.key?.id ?? "new"}
          open
          onOpenChange={(open) => !open && setDialog(null)}
          llmKey={dialog.key}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete ${deleting?.label ?? "key"}?`}
        description="Flows and playground settings that explicitly select this key will fail until another key is chosen."
        confirmLabel="Delete key"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </div>
  );
}
