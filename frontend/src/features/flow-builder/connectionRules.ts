/**
 * Client-side connection rules mirroring the backend graph validator
 * (`docs/contracts.md` §3): same type or target `any`, one edge per input
 * port, no self-loops, no cycles. The server validation remains authoritative.
 */

import type { EditorEdge, EditorNode } from "@/features/flow-builder/types";
import type { NodeDefinition, PortType } from "@/types/api";

export interface ConnectionAttempt {
  source: string | null;
  sourceHandle?: string | null;
  target: string | null;
  targetHandle?: string | null;
}

/** Whether a value of `source` type may flow into a port of `target` type. */
export function isPortCompatible(source: PortType, target: PortType): boolean {
  return target === "any" || source === target;
}

function wouldCreateCycle(source: string, target: string, edges: EditorEdge[]): boolean {
  // Adding source→target creates a cycle iff source is reachable from target.
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    const list = adjacency.get(edge.source) ?? [];
    list.push(edge.target);
    adjacency.set(edge.source, list);
  }
  const stack = [target];
  const seen = new Set<string>();
  while (stack.length > 0) {
    const current = stack.pop() as string;
    if (current === source) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    stack.push(...(adjacency.get(current) ?? []));
  }
  return false;
}

/**
 * Explain why a connection is not allowed, or return null when it is valid.
 * Messages are user-facing.
 */
export function connectionError(
  attempt: ConnectionAttempt,
  nodes: EditorNode[],
  edges: EditorEdge[],
  definitions: Map<string, NodeDefinition>,
): string | null {
  const { source, sourceHandle, target, targetHandle } = attempt;
  if (!source || !target || !sourceHandle || !targetHandle)
    return "Connect an output port to an input port.";
  if (source === target) return "A node cannot connect to itself.";

  const sourceNode = nodes.find((n) => n.id === source);
  const targetNode = nodes.find((n) => n.id === target);
  const sourceDef = sourceNode && definitions.get(sourceNode.data.nodeType);
  const targetDef = targetNode && definitions.get(targetNode.data.nodeType);
  if (!sourceDef || !targetDef) return "Unknown node type.";

  const outPort = sourceDef.outputs.find((p) => p.name === sourceHandle);
  const inPort = targetDef.inputs.find((p) => p.name === targetHandle);
  if (!outPort || !inPort) return "Unknown port.";
  if (!isPortCompatible(outPort.type, inPort.type)) {
    return `Type mismatch: ${outPort.label} (${outPort.type}) cannot feed ${inPort.label} (${inPort.type}).`;
  }
  if (edges.some((e) => e.target === target && e.targetHandle === targetHandle)) {
    return `${inPort.label} already has a connection. Remove it first.`;
  }
  if (wouldCreateCycle(source, target, edges)) return "This connection would create a cycle.";
  return null;
}
