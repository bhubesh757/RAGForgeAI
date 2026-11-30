import type { CopilotMessage, CopilotProposal } from "@/types/ai";

export interface ChatEntry extends CopilotMessage {
  proposals?: CopilotProposal[];
}

export type ProposalStatus = "applied" | "dismissed";

export interface ChatState {
  messages: ChatEntry[];
  statuses: Record<string, ProposalStatus>;
}

const key = (projectId: string) => `ragforge.copilot.${projectId}`;

export function loadChat(projectId: string): ChatState {
  try {
    const raw = sessionStorage.getItem(key(projectId));
    if (raw) {
      const parsed = JSON.parse(raw) as ChatState;
      if (Array.isArray(parsed.messages))
        return { messages: parsed.messages, statuses: parsed.statuses ?? {} };
    }
  } catch {
    /* storage unavailable or corrupt */
  }
  return { messages: [], statuses: {} };
}

export function saveChat(projectId: string, state: ChatState): void {
  try {
    sessionStorage.setItem(key(projectId), JSON.stringify(state));
  } catch {
    /* ignore */
  }
}
