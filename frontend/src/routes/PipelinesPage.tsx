import { Download, GitCompare, Play, Rocket, Save, Square } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { useParams } from "react-router-dom";

import { CodeBlock } from "@/components/CodeBlock";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select, Textarea } from "@/components/ui/input";
import { ErrorState, LoadingState, Spinner } from "@/components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { baselineSpec } from "@/features/pipelines/compare";
import { ComparePanel } from "@/features/pipelines/ComparePanel";
import { GeneratePanel, PresetGallery, SavedPipelines } from "@/features/pipelines/LibraryPanel";
import { PipelineCanvas } from "@/features/pipelines/PipelineCanvas";
import { DeployPipelineDialog, SavePipelineDialog } from "@/features/pipelines/PipelineDialogs";
import { RunResults } from "@/features/pipelines/RunResults";
import { describeRun, nodeState } from "@/features/pipelines/runState";
import { SpecEditor } from "@/features/pipelines/SpecEditor";
import { StageDetails } from "@/features/pipelines/StageDetails";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import {
  useCompiledPipeline,
  useCreatePipeline,
  useDebouncedValue,
  usePipelinePresets,
  usePipelineRun,
  usePipelines,
  useUpdatePipeline,
} from "@/hooks/usePipelines";
import { downloadText } from "@/lib/download";
import type { GeneratePipelineResult } from "@/types/ai";
import type { CodePipeline, PipelinePreset, PipelineSpec } from "@/types/pipelines";

const COMPILE_DEBOUNCE_MS = 300;

function sameSpec(a: PipelineSpec, b: PipelineSpec): boolean {
  return (Object.keys(a) as (keyof PipelineSpec)[]).every((key) => a[key] === b[key]);
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h2 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h2>
      {children}
    </section>
  );
}

/** Pipeline Studio: code-based LangGraph RAG pipelines rendered as a live flow. */
export function PipelinesPage() {
  const { projectId = "" } = useParams();
  const presets = usePipelinePresets();
  const pipelines = usePipelines(projectId);
  const knowledgeBases = useKnowledgeBases(projectId);
  const createPipeline = useCreatePipeline(projectId);
  const updatePipeline = useUpdatePipeline(projectId);
  const mainRun = usePipelineRun(projectId);
  const baselineRun = usePipelineRun(projectId);

  const [spec, setSpec] = useState<PipelineSpec | null>(null);
  const [activePresetId, setActivePresetId] = useState<string | null>(null);
  const [selectedPipelineId, setSelectedPipelineId] = useState<string | null>(null);
  const [draft, setDraft] = useState({ name: "", description: "" });
  const [kbChoice, setKbChoice] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [compare, setCompare] = useState(false);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [saveOpen, setSaveOpen] = useState(false);
  const [deployOpen, setDeployOpen] = useState(false);

  // Start from the first preset once the gallery has loaded.
  const firstPreset = presets.data?.[0];
  if (spec === null && firstPreset) {
    setSpec(firstPreset.spec);
    setActivePresetId(firstPreset.id);
    setDraft({ name: firstPreset.name, description: firstPreset.description });
  }

  const debouncedSpec = useDebouncedValue(spec, COMPILE_DEBOUNCE_MS);
  const compiled = useCompiledPipeline(debouncedSpec);
  const topology = compiled.data?.topology;

  const kbs = knowledgeBases.data ?? [];
  const knowledgeBaseId = kbChoice ?? kbs[0]?.id ?? "";
  const savedPipeline = pipelines.data?.find((p) => p.id === selectedPipelineId) ?? null;
  const dirty =
    savedPipeline !== null &&
    spec !== null &&
    (!sameSpec(spec, savedPipeline.spec) ||
      (savedPipeline.knowledge_base_id ?? "") !== knowledgeBaseId);
  const running = mainRun.state.phase === "running" || baselineRun.state.phase === "running";

  const labels = useMemo(
    () => Object.fromEntries((topology?.nodes ?? []).map((n) => [n.id, n.label])),
    [topology],
  );
  const selectedTopologyNode = topology?.nodes.find((n) => n.id === selectedNode) ?? null;

  const loadSpec = (next: PipelineSpec) => {
    setSpec(next);
    setSelectedNode(null);
  };

  const selectPreset = (preset: PipelinePreset) => {
    loadSpec(preset.spec);
    setActivePresetId(preset.id);
    setSelectedPipelineId(null);
    setDraft({ name: preset.name, description: preset.description });
  };

  const selectPipeline = (pipeline: CodePipeline) => {
    loadSpec(pipeline.spec);
    setActivePresetId(null);
    setSelectedPipelineId(pipeline.id);
    setDraft({ name: pipeline.name, description: pipeline.description });
    setKbChoice(pipeline.knowledge_base_id ?? null);
  };

  const applyGenerated = (result: GeneratePipelineResult) => {
    loadSpec(result.spec);
    setActivePresetId(null);
    setSelectedPipelineId(null);
    setDraft({ name: result.name, description: result.description });
  };

  const run = (event: { preventDefault: () => void }) => {
    event.preventDefault();
    if (!spec || question.trim() === "" || !knowledgeBaseId || running) return;
    const body = { question: question.trim(), knowledge_base_id: knowledgeBaseId };
    void mainRun.start({ ...body, spec });
    const baseline = compare ? baselineSpec(presets.data ?? [], spec) : null;
    if (baseline) void baselineRun.start({ ...body, spec: baseline });
    else baselineRun.reset();
  };

  const stop = () => {
    mainRun.stop();
    baselineRun.stop();
  };

  const save = (values: { name: string; description: string; asNew: boolean }) => {
    if (!spec) return;
    const input = {
      name: values.name,
      description: values.description,
      spec,
      knowledge_base_id: knowledgeBaseId || null,
    };
    const onSuccess = (pipeline: CodePipeline) => {
      setSelectedPipelineId(pipeline.id);
      setActivePresetId(null);
      setDraft({ name: pipeline.name, description: pipeline.description });
      setSaveOpen(false);
    };
    if (selectedPipelineId && !values.asNew) {
      updatePipeline.mutate({ id: selectedPipelineId, input }, { onSuccess });
    } else {
      createPipeline.mutate(input, { onSuccess });
    }
  };

  const deployBlocker = !savedPipeline
    ? "Save the pipeline first."
    : !savedPipeline.knowledge_base_id
      ? "Save the pipeline with a knowledge base first."
      : dirty
        ? "You have unsaved changes; save them before deploying."
        : null;

  const status = describeRun(mainRun.state, labels);

  return (
    <div className="p-4 md:p-6">
      <PageHeader
        title="Pipeline Studio"
        description="Code-based LangGraph RAG pipelines. Pick techniques, watch the graph run live, export the Python, deploy."
        actions={
          <>
            <Button
              variant="secondary"
              disabled={!spec}
              onClick={() => {
                createPipeline.reset();
                updatePipeline.reset();
                setSaveOpen(true);
              }}
            >
              <Save aria-hidden /> Save{dirty ? " *" : ""}
            </Button>
            <Button
              disabled={deployBlocker !== null}
              title={deployBlocker ?? undefined}
              onClick={() => setDeployOpen(true)}
            >
              <Rocket aria-hidden /> Deploy
            </Button>
          </>
        }
      />
      {deployBlocker && savedPipeline ? (
        <p className="-mt-4 mb-4 text-xs text-muted-foreground">{deployBlocker}</p>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[260px_minmax(0,1fr)_320px]">
        {/* Left: presets, saved pipelines, AI generation */}
        <div className="flex min-w-0 flex-col gap-5">
          <Section title="Generate with AI">
            <GeneratePanel
              projectId={projectId}
              knowledgeBaseId={knowledgeBaseId || null}
              onGenerated={applyGenerated}
            />
          </Section>
          <Section title="Saved pipelines">
            <SavedPipelines
              projectId={projectId}
              pipelines={pipelines.data}
              isLoading={pipelines.isLoading}
              error={pipelines.error}
              activeId={selectedPipelineId}
              onRetry={() => void pipelines.refetch()}
              onSelect={selectPipeline}
              onDeleted={(id) => {
                if (id === selectedPipelineId) setSelectedPipelineId(null);
              }}
            />
          </Section>
          <Section title="Presets">
            <PresetGallery
              presets={presets.data}
              isLoading={presets.isLoading}
              error={presets.error}
              activeId={activePresetId}
              onRetry={() => void presets.refetch()}
              onSelect={selectPreset}
            />
          </Section>
        </div>

        {/* Center: graph / code, stage details, results */}
        <div className="flex min-w-0 flex-col gap-4">
          <Card className="overflow-hidden">
            <Tabs defaultValue="flow" className="flex flex-col">
              <div className="flex flex-wrap items-center justify-between gap-2 pr-3">
                <TabsList className="border-b-0">
                  <TabsTrigger value="flow">Flow</TabsTrigger>
                  <TabsTrigger value="code">Python code</TabsTrigger>
                </TabsList>
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  {draft.name ? <span className="font-medium">{draft.name}</span> : null}
                  {compiled.isFetching ? <Spinner label="Compiling" /> : null}
                </div>
              </div>
              <TabsContent value="flow" className="border-t border-border">
                {compiled.error ? (
                  <div className="p-4">
                    <ErrorState error={compiled.error} onRetry={() => void compiled.refetch()} />
                  </div>
                ) : topology ? (
                  <>
                    <PipelineCanvas
                      topology={topology}
                      run={mainRun.state}
                      selectedId={selectedNode}
                      onSelect={setSelectedNode}
                    />
                    <div
                      className="flex flex-wrap gap-1 border-t border-border p-2"
                      role="group"
                      aria-label="Pipeline stages"
                    >
                      {topology.nodes
                        .filter((n) => n.kind === "stage")
                        .map((n) => (
                          <Button
                            key={n.id}
                            size="sm"
                            variant={selectedNode === n.id ? "primary" : "ghost"}
                            aria-pressed={selectedNode === n.id}
                            onClick={() => setSelectedNode(selectedNode === n.id ? null : n.id)}
                          >
                            {n.label}
                          </Button>
                        ))}
                    </div>
                    {selectedTopologyNode ? (
                      <StageDetails
                        node={selectedTopologyNode}
                        run={nodeState(mainRun.state, selectedTopologyNode.id)}
                        onClose={() => setSelectedNode(null)}
                      />
                    ) : null}
                  </>
                ) : (
                  <LoadingState label="Compiling pipeline" />
                )}
              </TabsContent>
              <TabsContent value="code" className="flex flex-col gap-2 border-t border-border p-4">
                {compiled.data ? (
                  <>
                    <div className="flex justify-end">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() =>
                          downloadText("pipeline.py", compiled.data.code, "text/x-python")
                        }
                      >
                        <Download aria-hidden /> Download pipeline.py
                      </Button>
                    </div>
                    <CodeBlock code={compiled.data.code} label="Generated Python pipeline" />
                  </>
                ) : (
                  <LoadingState label="Compiling pipeline" />
                )}
              </TabsContent>
            </Tabs>
          </Card>

          <Card className="p-4">
            <div aria-live="polite" className="mb-2 text-xs text-muted-foreground">
              {status}
            </div>
            {mainRun.state.phase === "failed" ? (
              <p role="alert" className="text-sm text-danger">
                {mainRun.state.error}
              </p>
            ) : null}
            {compare && baselineRun.state.phase !== "idle" ? (
              <ComparePanel current={mainRun.state} baseline={baselineRun.state} />
            ) : null}
            {mainRun.state.result ? (
              <div className={compare ? "mt-4 border-t border-border pt-4" : undefined}>
                <RunResults result={mainRun.state.result} />
              </div>
            ) : mainRun.state.phase === "idle" ? (
              <p className="text-sm text-muted-foreground">
                Ask a question to run the pipeline. Each stage lights up as LangGraph executes it.
              </p>
            ) : null}
          </Card>
        </div>

        {/* Right: run + spec editor */}
        <div className="flex min-w-0 flex-col gap-4">
          <Card className="p-4">
            <form onSubmit={run} className="flex flex-col gap-3">
              <Field
                id="pipeline-kb"
                label="Knowledge base"
                hint={
                  kbs.length === 0 && !knowledgeBases.isLoading
                    ? "Create a knowledge base first."
                    : undefined
                }
              >
                <Select
                  id="pipeline-kb"
                  value={knowledgeBaseId}
                  onChange={(e) => setKbChoice(e.target.value)}
                  aria-describedby="pipeline-kb-desc"
                >
                  {kbs.length === 0 ? <option value="">No knowledge bases</option> : null}
                  {kbs.map((kb) => (
                    <option key={kb.id} value={kb.id}>
                      {kb.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field id="pipeline-question" label="Question">
                <Textarea
                  id="pipeline-question"
                  rows={3}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(e);
                  }}
                />
              </Field>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--primary)]"
                  checked={compare}
                  disabled={running}
                  onChange={(e) => setCompare(e.target.checked)}
                />
                <GitCompare className="size-4" aria-hidden />
                Compare with naive similarity
              </label>
              <div className="flex gap-2">
                <Button
                  type="submit"
                  className="flex-1"
                  disabled={running || !spec || !knowledgeBaseId || question.trim() === ""}
                >
                  <Play aria-hidden /> {running ? "Running…" : "Run"}
                </Button>
                {running ? (
                  <Button variant="secondary" onClick={stop}>
                    <Square aria-hidden /> Stop
                  </Button>
                ) : null}
              </div>
            </form>
          </Card>

          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Pipeline spec</h2>
              {activePresetId ? (
                <Badge>preset</Badge>
              ) : savedPipeline ? (
                <Badge tone="info">saved</Badge>
              ) : null}
            </div>
            {spec ? (
              <SpecEditor
                spec={spec}
                disabled={running}
                onChange={(next) => {
                  setSpec(next);
                  setActivePresetId(null);
                }}
              />
            ) : presets.error ? (
              <ErrorState error={presets.error} onRetry={() => void presets.refetch()} />
            ) : (
              <LoadingState label="Loading spec" />
            )}
          </Card>
        </div>
      </div>

      <SavePipelineDialog
        open={saveOpen}
        onOpenChange={setSaveOpen}
        updating={selectedPipelineId !== null}
        initialName={draft.name}
        initialDescription={draft.description}
        pending={createPipeline.isPending || updatePipeline.isPending}
        error={createPipeline.error ?? updatePipeline.error}
        onSubmit={save}
      />
      {savedPipeline ? (
        <DeployPipelineDialog
          open={deployOpen}
          onOpenChange={setDeployOpen}
          projectId={projectId}
          pipelineId={savedPipeline.id}
          pipelineName={savedPipeline.name}
        />
      ) : null}
    </div>
  );
}
