/** Helpers to derive validation issues from client checks and server error responses. */

import { validateConfig } from "@/features/flow-builder/configSchema";
import type { EditorNode } from "@/features/flow-builder/types";
import { ApiError } from "@/services/http";
import type { NodeDefinition, ValidationIssue } from "@/types/api";

/** Client-side config issues for every node (schema checks only; server adds semantic checks). */
export function clientConfigIssues(
  nodes: EditorNode[],
  definitions: Map<string, NodeDefinition>,
): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  for (const node of nodes) {
    const definition = definitions.get(node.data.nodeType);
    if (!definition) {
      issues.push({
        code: "unknown_node_type",
        message: `Unknown node type "${node.data.nodeType}".`,
        severity: "error",
        node_id: node.id,
        edge_id: null,
        field: null,
      });
      continue;
    }
    for (const [field, message] of Object.entries(
      validateConfig(definition.config_schema, node.data.config),
    )) {
      issues.push({
        code: "invalid_config",
        message,
        severity: "error",
        node_id: node.id,
        edge_id: null,
        field,
      });
    }
  }
  return issues;
}

function isIssue(value: unknown): value is ValidationIssue {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as ValidationIssue).code === "string" &&
    typeof (value as ValidationIssue).message === "string"
  );
}

/** Extract validation issues from a 422 response (`details.issues`), if present. */
export function issuesFromError(error: unknown): ValidationIssue[] | null {
  if (!(error instanceof ApiError) || error.status !== 422) return null;
  const raw = error.details?.issues;
  if (!Array.isArray(raw)) return null;
  return raw.filter(isIssue).map((issue) => ({
    code: issue.code,
    message: issue.message,
    severity: issue.severity ?? "error",
    node_id: issue.node_id ?? null,
    edge_id: issue.edge_id ?? null,
    field: issue.field ?? null,
  }));
}
