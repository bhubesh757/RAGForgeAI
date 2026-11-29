import { CopyButton } from "@/components/CopyButton";

/** Monospace, horizontally scrollable snippet with a copy button. */
export function CodeBlock({ code, label }: { code: string; label: string }) {
  return (
    <div className="relative">
      <pre
        aria-label={label}
        tabIndex={0}
        className="max-h-72 overflow-auto rounded-md border border-border bg-muted p-3 pr-24 font-mono text-xs whitespace-pre"
      >
        {code}
      </pre>
      <div className="absolute top-2 right-2">
        <CopyButton value={code} label={`Copy ${label}`} />
      </div>
    </div>
  );
}
