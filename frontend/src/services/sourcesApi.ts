/** Website sources of a knowledge base (Contract S). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { KbSource, KbSourceCreateInput } from "@/types/sources";

const sourcesPath = (projectId: string, kbId: string) =>
  `/projects/${projectId}/knowledge-bases/${kbId}/sources`;

export const sourcesApi = {
  list: (projectId: string, kbId: string) => requestList<KbSource>(sourcesPath(projectId, kbId)),
  create: (projectId: string, kbId: string, body: KbSourceCreateInput) =>
    request<KbSource>(sourcesPath(projectId, kbId), { method: "POST", body }),
  sync: (projectId: string, kbId: string, sourceId: string) =>
    request<KbSource>(`${sourcesPath(projectId, kbId)}/${sourceId}/sync`, { method: "POST" }),
  remove: (projectId: string, kbId: string, sourceId: string) =>
    request<void>(`${sourcesPath(projectId, kbId)}/${sourceId}`, { method: "DELETE" }),
};
