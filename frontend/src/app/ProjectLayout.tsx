import {
  Activity,
  BookOpen,
  KeyRound,
  KeySquare,
  Plug,
  ChevronLeft,
  FlaskConical,
  LayoutDashboard,
  MessagesSquare,
  Network,
  Rocket,
  Settings,
  Workflow,
  History,
  LineChart,
} from "lucide-react";
import { NavLink, Outlet, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Copilot } from "@/features/ai/Copilot";
import { useProject } from "@/hooks/useProjects";
import { cn } from "@/lib/cn";

const NAV = [
  { to: "", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "flows", label: "Flows", icon: Workflow },
  { to: "pipelines", label: "Pipelines", icon: Network },
  { to: "knowledge-bases", label: "Knowledge bases", icon: BookOpen },
  { to: "playground", label: "Playground", icon: MessagesSquare },
  { to: "runs", label: "Runs", icon: History },
  { to: "deployments", label: "Deployments", icon: Rocket },
  { to: "api-keys", label: "API keys", icon: KeySquare },
  { to: "secrets", label: "Secrets", icon: KeyRound },
  { to: "mcp", label: "MCP", icon: Plug },
  { to: "settings", label: "Settings", icon: Settings },
] as const;

/** Workspace areas from the product spec that have no backend yet; shown honestly as planned. */
const PLANNED = [
  { label: "Evaluation", icon: FlaskConical },
  { label: "Monitoring", icon: LineChart },
] as const;

/** Project workspace: section navigation plus routed content. */
export function ProjectLayout() {
  const { projectId = "" } = useParams();
  const project = useProject(projectId);

  if (project.isLoading) return <LoadingState label="Loading project" />;
  if (project.error) {
    return (
      <div className="p-6">
        <ErrorState error={project.error} onRetry={() => void project.refetch()} />
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col md:flex-row">
      <nav
        aria-label="Project"
        className="shrink-0 border-b border-border bg-surface md:w-56 md:border-r md:border-b-0"
      >
        <div className="hidden px-3 pt-3 md:block">
          <NavLink
            to="/"
            className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            <ChevronLeft className="size-3.5" aria-hidden /> All projects
          </NavLink>
          <div className="mt-2 flex items-center gap-2">
            <Activity className="size-4 text-primary" aria-hidden />
            <span className="truncate font-semibold" title={project.data?.name}>
              {project.data?.name}
            </span>
          </div>
        </div>
        <ul className="flex gap-1 overflow-x-auto p-2 md:mt-2 md:flex-col md:overflow-visible">
          {NAV.map(({ to, label, icon: Icon, ...rest }) => (
            <li key={label}>
              <NavLink
                to={to}
                end={"end" in rest}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm whitespace-nowrap",
                    isActive
                      ? "bg-accent font-medium text-accent-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                  )
                }
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </NavLink>
            </li>
          ))}
          {PLANNED.map(({ label, icon: Icon }) => (
            <li key={label} className="hidden md:block">
              <span
                aria-disabled="true"
                title="Not available yet in this release"
                className="flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm text-muted-foreground/60"
              >
                <Icon className="size-4" aria-hidden />
                {label}
                <Badge className="ml-auto">Planned</Badge>
              </span>
            </li>
          ))}
        </ul>
      </nav>
      <div className="min-h-0 min-w-0 flex-1 overflow-y-auto">
        <Outlet />
      </div>
      <Copilot projectId={projectId} />
    </div>
  );
}
