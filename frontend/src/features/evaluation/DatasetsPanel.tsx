import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { NameDescriptionDialog } from "@/components/NameDescriptionDialog";
import { Button } from "@/components/ui/button";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useCreateEvalDataset, useDeleteEvalDataset } from "@/hooks/useEvaluations";
import { cn } from "@/lib/cn";
import type { EvalDataset } from "@/types/evaluation";

/** Dataset list with create and delete. */
export function DatasetsPanel({
  projectId,
  datasets,
  isLoading,
  error,
  onRetry,
  selectedId,
  onSelect,
}: {
  projectId: string;
  datasets: EvalDataset[];
  isLoading: boolean;
  error: unknown;
  onRetry: () => void;
  selectedId: string | null;
  onSelect: (datasetId: string | null) => void;
}) {
  const createDataset = useCreateEvalDataset(projectId);
  const deleteDataset = useDeleteEvalDataset(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [deleting, setDeleting] = useState<EvalDataset | null>(null);

  return (
    <section aria-label="Datasets" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
          Datasets
        </h2>
        <Button
          size="sm"
          onClick={() => {
            createDataset.reset();
            setCreateOpen(true);
          }}
        >
          <Plus aria-hidden /> New dataset
        </Button>
      </div>

      {isLoading ? (
        <LoadingState label="Loading datasets" />
      ) : error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : datasets.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border p-4 text-sm text-muted-foreground">
          A dataset is a list of test questions with the answers and documents you expect. Create
          one to start evaluating.
        </p>
      ) : (
        <ul className="flex flex-col gap-1">
          {datasets.map((dataset) => {
            const selected = dataset.id === selectedId;
            return (
              <li
                key={dataset.id}
                className={cn(
                  "flex items-center gap-1 rounded-md border border-transparent",
                  selected ? "border-border bg-accent/50" : "hover:bg-muted",
                )}
              >
                <button
                  type="button"
                  aria-current={selected ? "true" : undefined}
                  onClick={() => onSelect(dataset.id)}
                  className="flex min-w-0 flex-1 flex-col items-start px-3 py-2 text-left"
                >
                  <span className="w-full truncate text-sm font-medium">{dataset.name}</span>
                  <span className="text-xs text-muted-foreground">
                    {dataset.case_count} case{dataset.case_count === 1 ? "" : "s"}
                  </span>
                </button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete dataset ${dataset.name}`}
                  onClick={() => {
                    deleteDataset.reset();
                    setDeleting(dataset);
                  }}
                >
                  <Trash2 aria-hidden />
                </Button>
              </li>
            );
          })}
        </ul>
      )}

      <NameDescriptionDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="New dataset"
        submitLabel="Create"
        pending={createDataset.isPending}
        error={createDataset.error}
        onSubmit={(values) =>
          createDataset.mutate(values, {
            onSuccess: (dataset) => {
              setCreateOpen(false);
              onSelect(dataset.id);
            },
          })
        }
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete dataset"
        description={
          deleting
            ? `Delete “${deleting.name}” and its ${deleting.case_count} cases? This cannot be undone.`
            : ""
        }
        confirmLabel="Delete"
        pending={deleteDataset.isPending}
        error={deleteDataset.error}
        onConfirm={() =>
          deleting &&
          deleteDataset.mutate(deleting.id, {
            onSuccess: () => {
              if (deleting.id === selectedId) onSelect(null);
              setDeleting(null);
            },
          })
        }
      />
    </section>
  );
}
