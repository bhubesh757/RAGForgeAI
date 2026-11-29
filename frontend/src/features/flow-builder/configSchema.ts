/**
 * Interprets a node's Pydantic-generated JSON Schema (`config_schema`) into
 * form field specs, defaults, and client-side validation. Unsupported schema
 * shapes fall back to a JSON editor rather than being silently dropped.
 */

import type { JsonObject, JsonSchema } from "@/types/api";

export type FieldKind =
  | "string"
  | "text"
  | "integer"
  | "number"
  | "boolean"
  | "enum"
  | "multiEnum"
  | "stringList"
  | "json";

export interface FieldSpec {
  name: string;
  title: string;
  description: string;
  kind: FieldKind;
  required: boolean;
  nullable: boolean;
  enumValues: string[];
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
  defaultValue: unknown;
}

/** String fields whose names suggest long content get a textarea. */
const MULTILINE_FIELD_PATTERN = /prompt|template|text|instructions/i;

function resolveRef(schema: JsonSchema, root: JsonSchema): JsonSchema {
  if (!schema.$ref) return schema;
  const name = schema.$ref.split("/").pop() ?? "";
  return root.$defs?.[name] ?? schema;
}

/** Unwrap `Optional[X]` (anyOf [X, null]) and single-entry allOf wrappers. */
function unwrap(schema: JsonSchema, root: JsonSchema): { schema: JsonSchema; nullable: boolean } {
  let current = resolveRef(schema, root);
  let nullable = false;
  if (current.allOf?.length === 1)
    current = { ...resolveRef(current.allOf[0], root), ...current, allOf: undefined };
  const variants = current.anyOf ?? current.oneOf;
  if (variants) {
    const nonNull = variants.filter((v) => v.type !== "null");
    nullable = nonNull.length < variants.length;
    if (nonNull.length === 1) {
      const inner = resolveRef(nonNull[0], root);
      current = {
        ...inner,
        title: current.title ?? inner.title,
        description: current.description ?? inner.description,
        default: current.default ?? inner.default,
      };
    }
  }
  if (Array.isArray(current.type)) {
    nullable = nullable || current.type.includes("null");
    const nonNullTypes = current.type.filter((t) => t !== "null");
    current = { ...current, type: nonNullTypes.length === 1 ? nonNullTypes[0] : nonNullTypes };
  }
  return { schema: current, nullable };
}

function kindOf(name: string, schema: JsonSchema, root: JsonSchema): FieldKind {
  if (schema.enum && schema.enum.every((v) => typeof v === "string")) return "enum";
  if (schema.type === "array" && schema.items) {
    const items = unwrap(schema.items, root).schema;
    if (items.enum && items.enum.every((v) => typeof v === "string")) return "multiEnum";
    if (items.type === "string") return "stringList";
  }
  switch (schema.type) {
    case "string":
      return MULTILINE_FIELD_PATTERN.test(name) ? "text" : "string";
    case "integer":
      return "integer";
    case "number":
      return "number";
    case "boolean":
      return "boolean";
    default:
      return "json";
  }
}

/** Field specs for every property of an object schema, in declaration order. */
export function fieldsFromSchema(root: JsonSchema): FieldSpec[] {
  const required = new Set(root.required ?? []);
  return Object.entries(root.properties ?? {}).map(([name, raw]) => {
    const { schema, nullable } = unwrap(raw, root);
    const items =
      schema.type === "array" && schema.items ? unwrap(schema.items, root).schema : null;
    return {
      name,
      title: raw.title ?? schema.title ?? name,
      description: raw.description ?? schema.description ?? "",
      kind: kindOf(name, schema, root),
      required: required.has(name),
      nullable,
      enumValues: (schema.enum ?? items?.enum ?? []).map(String),
      minimum: schema.minimum ?? schema.exclusiveMinimum,
      maximum: schema.maximum ?? schema.exclusiveMaximum,
      minLength: schema.minLength,
      maxLength: schema.maxLength,
      // `in` keeps explicit `null` defaults (Optional fields), which `??` would drop.
      defaultValue: "default" in raw ? raw.default : schema.default,
    };
  });
}

/** Initial config for a new node: every field with a schema default. */
export function defaultConfig(root: JsonSchema): JsonObject {
  const config: JsonObject = {};
  for (const field of fieldsFromSchema(root)) {
    if (field.defaultValue !== undefined) config[field.name] = structuredClone(field.defaultValue);
  }
  return config;
}

function isEmpty(value: unknown): boolean {
  return value === undefined || value === null || value === "";
}

/** Validate one value against its field spec; returns a user-facing message or null. */
export function validateField(field: FieldSpec, value: unknown): string | null {
  if (isEmpty(value)) {
    return field.required && !field.nullable && field.defaultValue === undefined
      ? `${field.title} is required.`
      : null;
  }
  switch (field.kind) {
    case "integer":
    case "number": {
      if (typeof value !== "number" || Number.isNaN(value))
        return `${field.title} must be a number.`;
      if (field.kind === "integer" && !Number.isInteger(value))
        return `${field.title} must be a whole number.`;
      if (field.minimum !== undefined && value < field.minimum)
        return `${field.title} must be ≥ ${field.minimum}.`;
      if (field.maximum !== undefined && value > field.maximum)
        return `${field.title} must be ≤ ${field.maximum}.`;
      return null;
    }
    case "string":
    case "text": {
      if (typeof value !== "string") return `${field.title} must be text.`;
      if (field.minLength !== undefined && value.length < field.minLength) {
        return `${field.title} must be at least ${field.minLength} characters.`;
      }
      if (field.maxLength !== undefined && value.length > field.maxLength) {
        return `${field.title} must be at most ${field.maxLength} characters.`;
      }
      return null;
    }
    case "enum":
      return field.enumValues.includes(String(value))
        ? null
        : `${field.title} has an invalid value.`;
    case "boolean":
      return typeof value === "boolean" ? null : `${field.title} must be true or false.`;
    case "multiEnum":
      return Array.isArray(value) && value.every((v) => field.enumValues.includes(String(v)))
        ? null
        : `${field.title} has an invalid value.`;
    case "stringList":
      return Array.isArray(value) && value.every((v) => typeof v === "string")
        ? null
        : `${field.title} must be a list.`;
    case "json":
      return null;
  }
}

/** Validate a whole config; returns field name → message for invalid fields. */
export function validateConfig(root: JsonSchema, config: JsonObject): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const field of fieldsFromSchema(root)) {
    const message = validateField(field, config[field.name]);
    if (message) errors[field.name] = message;
  }
  return errors;
}
