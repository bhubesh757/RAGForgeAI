/** The signed-in user's personal LLM keys. Values are write-only. */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { LlmKey, LlmKeyCreateInput, LlmKeyUpdateInput } from "@/types/api";

const KEYS_PATH = "/me/llm-keys";

export const llmKeysApi = {
  list: () => requestList<LlmKey>(KEYS_PATH),
  create: (body: LlmKeyCreateInput) => request<LlmKey>(KEYS_PATH, { method: "POST", body }),
  update: (keyId: string, body: LlmKeyUpdateInput) =>
    request<LlmKey>(`${KEYS_PATH}/${keyId}`, { method: "PATCH", body }),
  remove: (keyId: string) => request<void>(`${KEYS_PATH}/${keyId}`, { method: "DELETE" }),
};
