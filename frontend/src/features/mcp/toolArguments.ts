/** Example arguments for an MCP tool, derived from its JSON Schema (for the "Try" dialog). */

import type { JsonObject, JsonSchema } from "@/types/api";

function exampleValue(schema: JsonSchema): unknown {
  if (schema.default !== undefined) return schema.default;
  if (schema.enum && schema.enum.length > 0) return schema.enum[0];
  const type = Array.isArray(schema.type) ? schema.type.find((t) => t !== "null") : schema.type;
  switch (type) {
    case "string":
      return "";
    case "integer":
    case "number":
      return 0;
    case "boolean":
      return false;
    case "array":
      return [];
    case "object":
      return {};
    default:
      return null;
  }
}

/** Required properties get placeholder values; optional ones are left out. */
export function exampleArguments(schema: JsonSchema | undefined): JsonObject {
  if (!schema?.properties) return {};
  const required = new Set(schema.required ?? []);
  const args: JsonObject = {};
  for (const [name, prop] of Object.entries(schema.properties)) {
    if (required.has(name)) args[name] = exampleValue(prop);
  }
  return args;
}
