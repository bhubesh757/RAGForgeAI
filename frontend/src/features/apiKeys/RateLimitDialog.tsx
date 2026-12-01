import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { API_KEY_MAX_RATE_PER_MIN } from "@/config/constants";
import { parseRateLimit } from "@/features/apiKeys/rateLimit";
import { useUpdateApiKeyRateLimit } from "@/hooks/useApiKeys";
import { errorMessage } from "@/services/http";
import type { ApiKey } from "@/types/api";

/** Set or clear one key's requests-per-minute override (Contract K). */
export function RateLimitDialog({
  projectId,
  apiKey,
  onOpenChange,
}: {
  projectId: string;
  apiKey: ApiKey;
  onOpenChange: (open: boolean) => void;
}) {
  const update = useUpdateApiKeyRateLimit(projectId);
  const [value, setValue] = useState(
    apiKey.rate_limit_per_minute ? String(apiKey.rate_limit_per_minute) : "",
  );
  const parsed = parseRateLimit(value);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!parsed.ok) return;
    update.mutate(
      { id: apiKey.id, rateLimit: parsed.value },
      { onSuccess: () => onOpenChange(false) },
    );
  };

  return (
    <Dialog
      open
      onOpenChange={onOpenChange}
      title={`Rate limit for ${apiKey.name}`}
      description="Requests per minute this key may make to deployments. Leave blank for the server default."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          id="key-rate-limit"
          label="Requests per minute"
          hint={`1–${API_KEY_MAX_RATE_PER_MIN}, or blank for the default.`}
          error={parsed.ok ? null : `Use a whole number from 1 to ${API_KEY_MAX_RATE_PER_MIN}.`}
        >
          <Input
            id="key-rate-limit"
            inputMode="numeric"
            aria-describedby="key-rate-limit-desc"
            aria-invalid={parsed.ok ? undefined : true}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </Field>
        {update.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(update.error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={!parsed.ok || update.isPending}>
            {update.isPending ? "Saving…" : "Save"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
