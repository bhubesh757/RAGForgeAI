import { Download, FlaskConical, Play, Upload } from "lucide-react";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CasesPanel } from "@/features/evaluation/CasesPanel";
import { DatasetsPanel } from "@/features/evaluation/DatasetsPanel";
import { ImportDialog } from "@/features/evaluation/ImportDialog";
import { MetricGuide } from "@/features/evaluation/MetricGuide";
import { RunDialog } from "@/features/evaluation/RunDialog";
import { RunReport } from "@/features/evaluation/RunReport";
import { CompareRuns, RunsList } from "@/features/evaluation/RunsPanel";
import { useEvalDatasets, useEvalRuns, useExportEvalDataset } from "@/hooks/useEvaluations";
import { downloadText } from "@/lib/download";
import { errorMessage } from "@/services/http";
import type { EvalDataset, EvalRun } from "@/types/evaluation";

type TabValue = "cases" | "runs";

function fileSlug(name: string): string {
  return (
    name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "dataset"
  );
}

/** Evaluation studio: datasets of test questions, evaluation runs and their reports. */
export function EvaluationPage() {
  const { projectId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const datasets = useEvalDatasets(projectId);

  const items = datasets.data ?? [];
  const requested = params.get("dataset");
  const dataset = items.find((d) => d.id === requested) ?? items[0] ?? null;

  const select = (datasetId: string | null) =>
    setParams(datasetId ? { dataset: datasetId } : {}, { replace: true });

  return (
    <div className="p-4 sm:p-6">
      <PageHeader
        title="Evaluation"
        description="Score flows and code pipelines against datasets of test questions: did they find the right documents, and did they answer correctly?"
      />
      <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <DatasetsPanel
          projectId={projectId}
          datasets={items}
          isLoading={datasets.isLoading}
          error={datasets.error}
          onRetry={() => void datasets.refetch()}
          selectedId={dataset?.id ?? null}
          onSelect={select}
        />
        <div className="flex min-w-0 flex-col gap-4">
          {dataset ? (
            <DatasetWorkspace key={dataset.id} projectId={projectId} dataset={dataset} />
          ) : datasets.isLoading || datasets.error ? null : (
            <EmptyState
              icon={<FlaskConical />}
              title="Create your first dataset"
              description="Add the questions your users ask, with the expected answer and the documents that should be found. Then run them against a flow or pipeline to measure quality."
            />
          )}
          <MetricGuide />
        </div>
      </div>
    </div>
  );
}

function DatasetWorkspace({ projectId, dataset }: { projectId: string; dataset: EvalDataset }) {
  const [params, setParams] = useSearchParams();
  const tab: TabValue = params.get("tab") === "runs" ? "runs" : "cases";
  const runId = params.get("run");
  const [runOpen, setRunOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const exportDataset = useExportEvalDataset(projectId);
  const runs = useEvalRuns(projectId, dataset.id);

  const updateParams = (patch: Record<string, string | null>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        next.set("dataset", dataset.id);
        for (const [key, value] of Object.entries(patch)) {
          if (value === null) next.delete(key);
          else next.set(key, value);
        }
        return next;
      },
      { replace: true },
    );

  const showRun = (run: EvalRun) => {
    setRunOpen(false);
    updateParams({ tab: "runs", run: run.id });
  };

  const exportJson = () =>
    exportDataset.mutate(dataset.id, {
      onSuccess: (body) =>
        downloadText(
          `${fileSlug(dataset.name)}.eval.json`,
          `${JSON.stringify(body, null, 2)}\n`,
          "application/json",
        ),
    });

  const runItems = runs.data ?? [];
  const selectedRunId = runId ?? runItems[0]?.id ?? null;

  return (
    <section aria-label={`Dataset ${dataset.name}`} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold break-words">{dataset.name}</h2>
          {dataset.description ? (
            <p className="text-sm text-muted-foreground">{dataset.description}</p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => setImportOpen(true)}>
            <Upload aria-hidden /> Import
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={exportDataset.isPending}
            onClick={exportJson}
          >
            <Download aria-hidden /> Export JSON
          </Button>
          <Button size="sm" onClick={() => setRunOpen(true)}>
            <Play aria-hidden /> Run evaluation
          </Button>
        </div>
      </div>
      {exportDataset.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(exportDataset.error)}
        </p>
      ) : null}

      <Tabs value={tab} onValueChange={(value) => updateParams({ tab: value })}>
        <TabsList aria-label="Dataset sections">
          <TabsTrigger value="cases">Cases ({dataset.case_count})</TabsTrigger>
          <TabsTrigger value="runs">Runs</TabsTrigger>
        </TabsList>
        <TabsContent value="cases" className="pt-4">
          <CasesPanel
            projectId={projectId}
            datasetId={dataset.id}
            onImport={() => setImportOpen(true)}
          />
        </TabsContent>
        <TabsContent value="runs" className="flex flex-col gap-6 pt-4">
          <RunsList
            projectId={projectId}
            datasetId={dataset.id}
            selectedRunId={selectedRunId}
            onSelect={(id) => updateParams({ run: id })}
            onRunEvaluation={() => setRunOpen(true)}
          />
          {selectedRunId ? (
            <RunReport
              key={selectedRunId}
              projectId={projectId}
              runId={selectedRunId}
              onRunCreated={showRun}
            />
          ) : null}
          {runItems.length > 0 ? (
            <section aria-label="Compare runs" className="flex flex-col gap-2">
              <h2 className="text-lg font-semibold">Compare runs</h2>
              <CompareRuns runs={runItems} />
            </section>
          ) : null}
        </TabsContent>
      </Tabs>

      <RunDialog
        projectId={projectId}
        dataset={dataset}
        open={runOpen}
        onOpenChange={setRunOpen}
        onStarted={showRun}
      />
      <ImportDialog
        projectId={projectId}
        datasetId={dataset.id}
        open={importOpen}
        onOpenChange={setImportOpen}
      />
    </section>
  );
}
