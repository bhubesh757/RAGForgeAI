import { HelpCircle } from "lucide-react";

import { METRIC_INFO } from "@/features/evaluation/metrics";

/** Collapsible plain-language explanation of every metric. */
export function MetricGuide() {
  const groups = new Map<string, { name: string; label: string; help: string }[]>();
  for (const [name, info] of Object.entries(METRIC_INFO)) {
    const list = groups.get(info.group) ?? [];
    list.push({ name, label: info.label, help: info.help });
    groups.set(info.group, list);
  }
  return (
    <details className="rounded-lg border border-border bg-surface p-3 text-sm">
      <summary className="flex cursor-pointer items-center gap-2 font-medium">
        <HelpCircle className="size-4 text-muted-foreground" aria-hidden />
        What do the metrics mean?
      </summary>
      <div className="mt-3 flex flex-col gap-3">
        <p className="text-muted-foreground">
          Every score is between 0 and 1 (higher is better) and is averaged over the cases that have
          the data for it. Retrieval metrics need expected sources; answer metrics need an expected
          answer. “k” is how many retrieved chunks are considered. A metric that could not be
          computed is shown as an error, never as 0.
        </p>
        {[...groups.entries()].map(([group, items]) => (
          <div key={group}>
            <h3 className="mb-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {group}
            </h3>
            <dl className="flex flex-col gap-1.5">
              {items.map((item) => (
                <div key={item.name}>
                  <dt className="inline font-medium">{item.label}: </dt>
                  <dd className="inline text-muted-foreground">{item.help}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </details>
  );
}
