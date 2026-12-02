/**
 * Public share URLs. The chat page and `widget.js` are served by this same frontend (GitHub Pages
 * under `/RAGForgeAI/`, or `/` locally), so links are built from the app's own origin and base path.
 */

/** Absolute base URL of the frontend, always ending with "/". */
export function appBaseUrl(
  origin: string = window.location.origin,
  basePath: string = import.meta.env.BASE_URL,
): string {
  const base = basePath.endsWith("/") ? basePath : `${basePath}/`;
  return new URL(base, origin).href;
}

/** Hosted chat page for a public id. */
export function shareUrl(publicId: string, base: string = appBaseUrl()): string {
  return `${base}c/${encodeURIComponent(publicId)}`;
}

/** Copy-paste `<script>` tag that adds the chat bubble to any website. */
export function widgetSnippet(publicId: string, base: string = appBaseUrl()): string {
  return `<script src="${base}widget.js" data-chat="${publicId}" async></script>`;
}
