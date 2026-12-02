import { WEB_SOURCE_MAX_PAGES } from "@/config/constants";
import { safeHttpUrl } from "@/features/trust/safeUrl";

/** Validate the add-source form; returns an error message or null. */
export function validateSourceForm(url: string, maxPages: string): string | null {
  if (!safeHttpUrl(url.trim())) return "Enter a full http:// or https:// URL.";
  if (!/^\d+$/.test(maxPages) || Number(maxPages) < 1 || Number(maxPages) > WEB_SOURCE_MAX_PAGES)
    return `Max pages must be between 1 and ${WEB_SOURCE_MAX_PAGES}.`;
  return null;
}
