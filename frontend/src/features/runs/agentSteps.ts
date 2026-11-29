/**
 * Agent step records from an `orchestration.agent` node's answer metadata
 * (`outputs.answer.metadata.steps`, see backend `app/orchestration/agent.py`).
 */

export interface AgentToolCallStep {
  type: "tool_call";
  step: number;
  tool: string;
  call_id?: string;
  arguments_preview: string;
  result_preview: string;
  is_error: boolean;
  duration_ms: number;
}

export interface AgentAnswerStep {
  type: "answer";
  step: number;
  text_preview: string;
  duration_ms: number;
}

export type AgentStep = AgentToolCallStep | AgentAnswerStep;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asStep(raw: unknown): AgentStep | null {
  if (!isRecord(raw)) return null;
  const step = typeof raw.step === "number" ? raw.step : 0;
  const duration = typeof raw.duration_ms === "number" ? raw.duration_ms : 0;
  if (raw.type === "tool_call" && typeof raw.tool === "string") {
    return {
      type: "tool_call",
      step,
      tool: raw.tool,
      call_id: typeof raw.call_id === "string" ? raw.call_id : undefined,
      arguments_preview: typeof raw.arguments_preview === "string" ? raw.arguments_preview : "",
      result_preview: typeof raw.result_preview === "string" ? raw.result_preview : "",
      is_error: raw.is_error === true,
      duration_ms: duration,
    };
  }
  if (raw.type === "answer") {
    return {
      type: "answer",
      step,
      text_preview: typeof raw.text_preview === "string" ? raw.text_preview : "",
      duration_ms: duration,
    };
  }
  return null;
}

/** Steps recorded in a node's outputs, or null when the outputs carry none. */
export function agentStepsFromOutputs(outputs: unknown): AgentStep[] | null {
  if (!isRecord(outputs)) return null;
  for (const value of Object.values(outputs)) {
    if (isRecord(value) && isRecord(value.metadata) && Array.isArray(value.metadata.steps)) {
      return value.metadata.steps.map(asStep).filter((s): s is AgentStep => s !== null);
    }
  }
  return null;
}
