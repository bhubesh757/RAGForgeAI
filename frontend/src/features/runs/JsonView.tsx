import { JSON_PREVIEW_MAX_CHARS } from "@/config/constants";
import { truncate } from "@/lib/format";

/** Read-only, size-capped JSON block (values arrive already redacted by the server). */
export function JsonView({ value, label }: { value: unknown; label: string }) {
  const text = value === undefined || value === null ? "null" : JSON.stringify(value, null, 2);
  return (
    <pre
      aria-label={label}
      tabIndex={0}
      className="max-h-64 overflow-auto rounded-md bg-muted p-2 font-mono text-xs whitespace-pre-wrap break-words"
    >
      {truncate(text, JSON_PREVIEW_MAX_CHARS)}
    </pre>
  );
}
