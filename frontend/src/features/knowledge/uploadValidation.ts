/** Client-side upload pre-checks (fast feedback only; the server re-validates type, signature and size). */

import { ALLOWED_UPLOAD_EXTENSIONS, MAX_UPLOAD_BYTES } from "@/config/constants";
import { formatBytes } from "@/lib/format";

/** Lower-cased extension including the dot, or "" when absent. */
function extensionOf(filename: string): string {
  const dot = filename.lastIndexOf(".");
  return dot <= 0 ? "" : filename.slice(dot).toLowerCase();
}

/** Return a user-facing reason the file cannot be uploaded, or null when it passes. */
export function uploadProblem(file: File, maxBytes: number = MAX_UPLOAD_BYTES): string | null {
  const extension = extensionOf(file.name);
  if (!(ALLOWED_UPLOAD_EXTENSIONS as readonly string[]).includes(extension)) {
    return `${file.name}: unsupported file type. Allowed: ${ALLOWED_UPLOAD_EXTENSIONS.join(", ")}.`;
  }
  if (file.size === 0) return `${file.name}: the file is empty.`;
  if (file.size > maxBytes) {
    return `${file.name}: ${formatBytes(file.size)} exceeds the ${formatBytes(maxBytes)} limit.`;
  }
  return null;
}
