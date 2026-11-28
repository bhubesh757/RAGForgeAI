import type { RouteObject } from "react-router-dom";

import { AppShell } from "@/app/AppShell";
import { ProjectLayout } from "@/app/ProjectLayout";
import { RequireAuth } from "@/app/RequireAuth";
import { AuthPage } from "@/routes/AuthPage";
import { DashboardPage } from "@/routes/DashboardPage";
import { FlowsPage } from "@/routes/FlowsPage";
import { KnowledgeBaseDetailPage } from "@/routes/KnowledgeBaseDetailPage";
import { KnowledgeBasesPage } from "@/routes/KnowledgeBasesPage";
import { NotFoundPage } from "@/routes/NotFoundPage";
import { PlaygroundPage } from "@/routes/PlaygroundPage";
import { ProjectOverviewPage } from "@/routes/ProjectOverviewPage";
import { RunDetailPage } from "@/routes/RunDetailPage";
import { RunsPage } from "@/routes/RunsPage";
import { SettingsPage } from "@/routes/SettingsPage";

/** Application route tree (shared by the browser router and tests). */
export const routes: RouteObject[] = [
  { path: "/login", element: <AuthPage mode="login" /> },
  { path: "/register", element: <AuthPage mode="register" /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppShell />,
        children: [
          { index: true, element: <DashboardPage /> },
          {
            path: "projects/:projectId",
            element: <ProjectLayout />,
            children: [
              { index: true, element: <ProjectOverviewPage /> },
              { path: "flows", element: <FlowsPage /> },
              {
                path: "flows/:flowId",
                // Code-split: React Flow is only needed in the builder.
                lazy: async () => ({
                  Component: (await import("@/routes/FlowBuilderPage")).FlowBuilderPage,
                }),
              },
              { path: "knowledge-bases", element: <KnowledgeBasesPage /> },
              { path: "knowledge-bases/:kbId", element: <KnowledgeBaseDetailPage /> },
              { path: "playground", element: <PlaygroundPage /> },
              { path: "runs", element: <RunsPage /> },
              { path: "runs/:runId", element: <RunDetailPage /> },
              { path: "settings", element: <SettingsPage /> },
            ],
          },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
