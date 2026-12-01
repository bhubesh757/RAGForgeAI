import { Globe } from "lucide-react";

import { safeHttpUrl } from "@/features/trust/safeUrl";

/** "from URL" marker linking to the web page a document or citation was imported from. */
export function SourceUrlLink({ url }: { url: string | null | undefined }) {
  const href = safeHttpUrl(url);
  if (!href) return null;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      title={href}
      className="mt-0.5 inline-flex max-w-full items-center gap-1 text-xs text-primary hover:underline"
    >
      <Globe className="size-3 shrink-0" aria-hidden />
      <span className="truncate">from {new URL(href).host}</span>
    </a>
  );
}
