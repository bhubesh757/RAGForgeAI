/** Palette category labels and ordering (keys from backend `NodeCategory`). */

import type { NodeCategory } from "@/types/api";

export const CATEGORY_ORDER: NodeCategory[] = [
  "input_output",
  "knowledge",
  "retrieval",
  "prompts",
  "models",
  "logic",
  "transform",
  "orchestration",
  "tools",
];

export const CATEGORY_LABELS: Record<NodeCategory, string> = {
  input_output: "Input / Output",
  knowledge: "Knowledge",
  retrieval: "Retrieval",
  prompts: "Prompts",
  models: "Models",
  logic: "Logic",
  transform: "Transform",
  orchestration: "Orchestration",
  tools: "Tools",
};
