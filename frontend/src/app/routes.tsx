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
    // v0.5 public chat: logged-out, outside the app shell (also the widget's iframe).
    path: "/c/:publicId",
    lazy: async () => ({
      Component: (await import("@/routes/PublicChatPage")).PublicChatPage,
    }),
  },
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
              {
                path: "pipelines",
                lazy: async () => ({
                  Component: (await import("@/routes/PipelinesPage")).PipelinesPage,
                }),
              },
              {
                path: "evaluation",
                lazy: async () => ({
                  Component: (await import("@/routes/EvaluationPage")).EvaluationPage,
                }),
              },
              {
                path: "monitoring",
                lazy: async () => ({
                  Component: (await import("@/routes/MonitoringPage")).MonitoringPage,
                }),
              },
              { path: "knowledge-bases", element: <KnowledgeBasesPage /> },
              { path: "knowledge-bases/:kbId", element: <KnowledgeBaseDetailPage /> },
              { path: "playground", element: <PlaygroundPage /> },
              { path: "runs", element: <RunsPage /> },
              { path: "runs/:runId", element: <RunDetailPage /> },
              {
                path: "deployments",
                lazy: async () => ({
                  Component: (await import("@/routes/DeploymentsPage")).DeploymentsPage,
                }),
              },
              {
                path: "api-keys",
                lazy: async () => ({
                  Component: (await import("@/routes/ApiKeysPage")).ApiKeysPage,
                }),
              },
              {
                path: "secrets",
                lazy: async () => ({
                  Component: (await import("@/routes/SecretsPage")).SecretsPage,
                }),
              },
              {
                path: "mcp",
                lazy: async () => ({ Component: (await import("@/routes/McpPage")).McpPage }),
              },
              { path: "settings", element: <SettingsPage /> },
            ],
          },
          {
            path: "account/api-keys",
            lazy: async () => ({
              Component: (await import("@/routes/AccountApiKeysPage")).AccountApiKeysPage,
            }),
          },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
