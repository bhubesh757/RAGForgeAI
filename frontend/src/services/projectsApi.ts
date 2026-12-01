/** Project endpoints (`/projects`). */

import { request } from "@/services/http";
import type { ListResponse, Project, ProjectInput, ProjectOverview } from "@/types/api";

export const projectsApi = {
  list: () => request<ListResponse<Project>>("/projects"),
  get: (projectId: string) => request<Project>(`/projects/${projectId}`),
  overview: (projectId: string) => request<ProjectOverview>(`/projects/${projectId}/overview`),
  create: (body: ProjectInput) => request<Project>("/projects", { method: "POST", body }),
  /** v0.5: create (or return) the bundled sample project. */
  createSample: () => request<Project>("/projects/sample", { method: "POST" }),
  update: (projectId: string, body: Partial<ProjectInput>) =>
    request<Project>(`/projects/${projectId}`, { method: "PATCH", body }),
  remove: (projectId: string) => request<void>(`/projects/${projectId}`, { method: "DELETE" }),
};
