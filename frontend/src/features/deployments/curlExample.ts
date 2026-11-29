/** Example requests for deployment endpoints. */

import { NODE_TYPE_INPUT } from "@/config/constants";
import type { FlowGraph } from "@/types/api";

/** Example request body: one placeholder per Input node (inputs are keyed by node ID). */
export function exampleInputs(graph: FlowGraph | undefined): Record<string, string> {
  const ids = (graph?.nodes ?? []).filter((n) => n.type === NODE_TYPE_INPUT).map((n) => n.id);
  return Object.fromEntries((ids.length > 0 ? ids : ["input_1"]).map((id) => [id, "Hello"]));
}

/** `curl` invocation for a deployment (the key is read from an env var, never inlined). */
export function curlExample(invokeUrl: string, inputs: Record<string, string>): string {
  const body = JSON.stringify({ inputs }).replace(/'/g, "'\\''");
  return [
    `curl -X POST "${invokeUrl}" \\`,
    `  -H "Authorization: Bearer $RAGFORGE_API_KEY" \\`,
    `  -H "Content-Type: application/json" \\`,
    `  -d '${body}'`,
  ].join("\n");
}
