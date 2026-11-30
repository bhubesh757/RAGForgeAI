import { runProgress } from "@/features/evaluation/metrics";
import { cn } from "@/lib/cn";
import type { EvalRun } from "@/types/evaluation";

/** Accessible progress bar: completed / total cases. */
export function ProgressBar({
  run,
  label,
  className,
}: {
  run: Pick<EvalRun, "total" | "completed" | "failed" | "status">;
  label: string;
  className?: string;
}) {
  const percent = runProgress(run);
  return (
    <div className={cn("flex min-w-32 items-center gap-2", className)}>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={run.total}
        aria-valuenow={run.completed}
        aria-valuetext={`${run.completed} of ${run.total} cases`}
        className="h-2 flex-1 overflow-hidden rounded-full bg-muted"
      >
        <div
          className={cn(
            "h-full rounded-full transition-[width]",
            run.status === "failed" ? "bg-danger" : run.failed > 0 ? "bg-warning" : "bg-primary",
          )}
          style={{ width: `${percent}%` }}
        />
      </div>
      <span className="text-xs whitespace-nowrap text-muted-foreground tabular-nums">
        {run.completed}/{run.total}
      </span>
    </div>
  );
}
