import { ExternalLink } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { safeHttpUrl } from "@/features/trust/safeUrl";
import type { PublicCitation } from "@/types/share";

/** Numbered source cards for a chat answer; links only for http(s) page URLs. */
export function PublicCitations({ citations }: { citations: PublicCitation[] }) {
  if (citations.length === 0) return null;
  return (
    <section aria-label="Sources" className="mt-3 border-t border-border pt-2">
      <h4 className="mb-1 text-xs font-semibold text-muted-foreground">Sources</h4>
      <ol className="space-y-1.5">
        {citations.map((c) => {
          const href = safeHttpUrl(c.source_url);
          return (
            <li key={c.n} className="text-xs">
              <details>
                <summary className="flex cursor-pointer flex-wrap items-center gap-1.5">
                  <Badge tone="info">[{c.n}]</Badge>
                  <span className="font-medium break-all">{c.title}</span>
                </summary>
                <p className="mt-1 text-muted-foreground">{c.snippet}</p>
                {href ? (
                  <a
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer nofollow"
                    className="mt-1 inline-flex items-center gap-1 break-all text-primary hover:underline"
                  >
                    <ExternalLink className="size-3" aria-hidden /> {href}
                  </a>
                ) : null}
              </details>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
