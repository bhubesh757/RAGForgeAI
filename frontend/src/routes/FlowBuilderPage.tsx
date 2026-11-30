import { ReactFlowProvider } from "@xyflow/react";
import {
  CheckCircle2,
  Download,
  History,
  PanelLeft,
  Play,
  Redo2,
  Save,
  ShieldCheck,
  Square,
  Undo2,
  Upload,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { Link, useBlocker, useParams } from "react-router-dom";
import { useShallow } from "zustand/react/shallow";

import { Button } from "@/components/ui/button";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  FLOW_EXPORT_FILE_SUFFIX,
  NODE_TYPE_INPUT,
  PALETTE_INSERT_OFFSET,
} from "@/config/constants";
import { defaultConfig } from "@/features/flow-builder/configSchema";
import { FlowEditorContext } from "@/features/flow-builder/editorContext";
import { FlowCanvas } from "@/features/flow-builder/FlowCanvas";
import {
  FlowImportError,
  parseFlowFile,
  serializeFlowFile,
} from "@/features/flow-builder/flowFile";
import { editorToGraph } from "@/features/flow-builder/graphConversion";
import { clientConfigIssues, issuesFromError } from "@/features/flow-builder/issues";
import { NodeConfigPanel } from "@/features/flow-builder/NodeConfigPanel";
import { NodePalette } from "@/features/flow-builder/NodePalette";
import { RunInputsDialog } from "@/features/flow-builder/RunInputsDialog";
import { VersionsDialog } from "@/features/flow-builder/VersionsDialog";
import { isTerminalRunStatus } from "@/features/runs/runTrace";
import { RunTracePanel } from "@/features/runs/RunTracePanel";
import { useLlmProviders, useNodeTypes, useProjectProviders } from "@/hooks/useCatalog";
import { useFlow, useRunFlow, useUpdateFlow, useValidateFlow } from "@/hooks/useFlows";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import { useMcpServers } from "@/hooks/useMcp";
import { useCancelRun, useLiveRunTrace } from "@/hooks/useRuns";
import { useSecrets } from "@/hooks/useSecrets";
import { downloadText } from "@/lib/download";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";
import { useFlowEditorStore } from "@/stores/flowEditorStore";
import type { Flow, NodeDefinition } from "@/types/api";

type Notice = { tone: "info" | "success" | "error"; text: string };

const NOTICE_CLASSES: Record<Notice["tone"], string> = {
  info: "border-border bg-surface",
  success: "border-success/40 bg-success/10",
  error: "border-danger/40 bg-danger/10",
};

/** Visual workflow builder: palette, canvas, node inspector, save/validate/version/run, live trace. */
export function FlowBuilderPage() {
  const { projectId = "", flowId = "" } = useParams();
  const flowQuery = useFlow(projectId, flowId);
  const nodeTypes = useNodeTypes();
  const knowledgeBases = useKnowledgeBases(projectId);
  const llmProviders = useLlmProviders();
  const projectProviders = useProjectProviders(projectId);
  const secrets = useSecrets(projectId);
  const mcpServers = useMcpServers(projectId);

  const { nodes, edges, viewport, dirty, issues, selectedNodeId, canUndo, canRedo } =
    useFlowEditorStore(
      useShallow((s) => ({
        nodes: s.nodes,
        edges: s.edges,
        viewport: s.viewport,
        dirty: s.dirty,
        issues: s.issues,
        selectedNodeId: s.selectedNodeId,
        canUndo: s.past.length > 0,
        canRedo: s.future.length > 0,
      })),
    );
  // Actions are stable functions; reading them once avoids re-subscribing effects.
  const store = useFlowEditorStore.getState();
  const loadedFlowId = useRef<string | null>(null);

  const [notice, setNotice] = useState<Notice | null>(null);
  const [runDialogOpen, setRunDialogOpen] = useState(false);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const update = useUpdateFlow(projectId, flowId);
  const validate = useValidateFlow(projectId, flowId);
  const runFlow = useRunFlow(projectId, flowId);
  const cancelRun = useCancelRun(projectId);
  const trace = useLiveRunTrace(projectId, activeRunId);

  const definitions = useMemo(
    () => new Map<string, NodeDefinition>((nodeTypes.data ?? []).map((d) => [d.type, d])),
    [nodeTypes.data],
  );

  // Load the saved graph into the editor once per flow.
  useEffect(() => {
    if (flowQuery.data && loadedFlowId.current !== flowId) {
      loadedFlowId.current = flowId;
      store.load(flowQuery.data.graph);
    }
  }, [flowQuery.data, flowId, store]);

  const currentGraph = useCallback(
    () => editorToGraph(nodes, edges, viewport),
    [nodes, edges, viewport],
  );

  const save = useCallback(async (): Promise<boolean> => {
    try {
      await update.mutateAsync({ graph: currentGraph() });
      store.markSaved();
      setNotice({ tone: "success", text: "Saved." });
      return true;
    } catch (error) {
      setNotice({ tone: "error", text: `Save failed: ${errorMessage(error)}` });
      return false;
    }
  }, [update, currentGraph, store]);

  const runValidation = async () => {
    try {
      const result = await validate.mutateAsync(currentGraph());
      const all = [...clientConfigIssues(nodes, definitions), ...result.issues];
      store.setIssues(result.issues);
      const errors = all.filter((i) => i.severity === "error").length;
      setNotice(
        result.valid && errors === 0
          ? { tone: "success", text: "Flow is valid." }
          : {
              tone: "error",
              text: `${errors} validation error(s). Select a highlighted node to fix it.`,
            },
      );
    } catch (error) {
      setNotice({ tone: "error", text: `Validation failed: ${errorMessage(error)}` });
    }
  };

  const startRun = async (inputs: Record<string, string>) => {
    if (dirty && !(await save())) return;
    try {
      const run = await runFlow.mutateAsync({ inputs });
      store.setIssues([]);
      setActiveRunId(run.id);
      setRunDialogOpen(false);
      setNotice(null);
    } catch (error) {
      const serverIssues = issuesFromError(error);
      if (serverIssues) store.setIssues(serverIssues);
      setRunDialogOpen(false);
      setNotice({ tone: "error", text: `Run rejected: ${errorMessage(error)}` });
    }
  };

  const addNodeAt = useCallback(
    (definition: NodeDefinition, position: { x: number; y: number }) =>
      store.addNode(definition, position, defaultConfig(definition.config_schema)),
    [store],
  );

  const addFromPalette = (definition: NodeDefinition) => {
    const offset = nodes.length * PALETTE_INSERT_OFFSET;
    addNodeAt(definition, { x: offset, y: offset });
    setPaletteOpen(false);
  };

  const onRestored = (flow: Flow) => {
    store.load(flow.graph);
    setVersionsOpen(false);
    setNotice({ tone: "success", text: "Version restored into the draft." });
  };

  const onImport = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const graph = parseFlowFile(await file.text());
      store.load(graph);
      store.markDirty();
      setNotice({
        tone: "info",
        text: `Imported ${graph.nodes.length} nodes. Save to keep the changes.`,
      });
    } catch (error) {
      setNotice({
        tone: "error",
        text:
          error instanceof FlowImportError ? `Import failed: ${error.message}` : "Import failed.",
      });
    }
  };

  // Keyboard shortcuts: save, undo, redo.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const mod = event.metaKey || event.ctrlKey;
      if (!mod) return;
      const target = event.target as HTMLElement | null;
      const typing = target?.closest("input, textarea, select, [contenteditable=true]");
      const key = event.key.toLowerCase();
      if (key === "s") {
        event.preventDefault();
        void save();
      } else if (!typing && key === "z") {
        event.preventDefault();
        if (event.shiftKey) store.redo();
        else store.undo();
      } else if (!typing && key === "y") {
        event.preventDefault();
        store.redo();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [save, store]);

  // Warn before leaving with unsaved changes.
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);
  const blocker = useBlocker(dirty);
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    if (window.confirm("You have unsaved changes. Leave anyway?")) blocker.proceed();
    else blocker.reset();
  }, [blocker]);

  if (flowQuery.isLoading || nodeTypes.isLoading) return <LoadingState label="Loading flow" />;
  if (flowQuery.error)
    return (
      <div className="p-6">
        <ErrorState error={flowQuery.error} onRetry={() => void flowQuery.refetch()} />
      </div>
    );
  if (nodeTypes.error)
    return (
      <div className="p-6">
        <ErrorState error={nodeTypes.error} onRetry={() => void nodeTypes.refetch()} />
      </div>
    );

  const flow = flowQuery.data;
  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? null;
  const runActive = trace.state !== null && !isTerminalRunStatus(trace.state.status);
  const inputNodes = nodes.filter((n) => n.data.nodeType === NODE_TYPE_INPUT);
  const saveLabel = update.isPending ? "Saving…" : dirty ? "Unsaved changes" : "All changes saved";
  const nodeLabels = Object.fromEntries(
    nodes.map((n) => [
      n.id,
      n.data.label || definitions.get(n.data.nodeType)?.display_name || n.id,
    ]),
  );

  return (
    <FlowEditorContext.Provider value={{ definitions, runNodes: trace.state?.nodes ?? {} }}>
      <div className="flex h-full min-h-0 flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b border-border bg-surface px-3 py-2">
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="Toggle node palette"
            onClick={() => setPaletteOpen((v) => !v)}
          >
            <PanelLeft />
          </Button>
          <div className="mr-auto min-w-0">
            <h1 className="truncate text-sm font-semibold">{flow?.name}</h1>
            <p className="text-xs text-muted-foreground" aria-live="polite">
              {saveLabel}
              {flow && flow.latest_version > 0 ? ` · latest version v${flow.latest_version}` : ""}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Undo"
            title="Undo (Ctrl+Z)"
            disabled={!canUndo}
            onClick={store.undo}
          >
            <Undo2 />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Redo"
            title="Redo (Ctrl+Shift+Z)"
            disabled={!canRedo}
            onClick={store.redo}
          >
            <Redo2 />
          </Button>
          <Button variant="secondary" size="sm" onClick={() => fileInput.current?.click()}>
            <Upload /> Import
          </Button>
          <input
            ref={fileInput}
            type="file"
            accept="application/json,.json"
            className="hidden"
            aria-label="Import flow file"
            onChange={(e) => void onImport(e)}
          />
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              downloadText(
                `${flow?.name ?? "flow"}${FLOW_EXPORT_FILE_SUFFIX}`,
                serializeFlowFile(flow?.name ?? "flow", currentGraph()),
                "application/json",
              )
            }
          >
            <Download /> Export
          </Button>
          <Button variant="secondary" size="sm" onClick={() => setVersionsOpen(true)}>
            <History /> Versions
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={validate.isPending}
            onClick={() => void runValidation()}
          >
            <ShieldCheck /> {validate.isPending ? "Validating…" : "Validate"}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!dirty || update.isPending}
            onClick={() => void save()}
            title="Save (Ctrl+S)"
          >
            <Save /> Save
          </Button>
          {runActive && activeRunId ? (
            <Button
              variant="danger"
              size="sm"
              disabled={cancelRun.isPending}
              onClick={() => cancelRun.mutate(activeRunId)}
            >
              <Square /> Stop
            </Button>
          ) : (
            <Button
              size="sm"
              disabled={nodes.length === 0 || runFlow.isPending}
              onClick={() => setRunDialogOpen(true)}
            >
              <Play /> Run
            </Button>
          )}
        </div>

        {notice ? (
          <div
            role={notice.tone === "error" ? "alert" : "status"}
            className={cn(
              "flex items-center gap-2 border-b px-3 py-2 text-sm",
              NOTICE_CLASSES[notice.tone],
            )}
          >
            {notice.tone === "success" ? (
              <CheckCircle2 className="size-4 text-success" aria-hidden />
            ) : null}
            <span className="flex-1">{notice.text}</span>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => setNotice(null)}
              className="rounded p-1 hover:bg-muted"
            >
              <X className="size-4" />
            </button>
          </div>
        ) : null}

        <div className="relative flex min-h-0 flex-1">
          <div
            className={cn(
              "w-64 shrink-0 border-r border-border bg-surface",
              paletteOpen ? "absolute inset-y-0 left-0 z-10 shadow-lg" : "hidden md:block",
            )}
          >
            <NodePalette definitions={nodeTypes.data ?? []} onAdd={addFromPalette} />
          </div>
          <div className="min-w-0 flex-1">
            {nodes.length === 0 ? (
              <div className="pointer-events-none absolute inset-x-0 top-1/3 z-[5] mx-auto max-w-sm text-center text-sm text-muted-foreground">
                Drag nodes from the palette (or use their + button) to start. Connect an output port
                to a compatible input port.
              </div>
            ) : null}
            <ReactFlowProvider>
              <FlowCanvas
                onDropNodeType={(type, position) => {
                  const definition = definitions.get(type);
                  if (definition) addNodeAt(definition, position);
                }}
                onConnectionRejected={(reason) => setNotice({ tone: "error", text: reason })}
              />
            </ReactFlowProvider>
          </div>
          {selectedNode ? (
            <div className="absolute inset-y-0 right-0 z-10 w-80 border-l border-border bg-surface shadow-lg lg:static lg:shadow-none">
              <NodeConfigPanel
                node={selectedNode}
                definition={definitions.get(selectedNode.data.nodeType)}
                issues={issues.filter((i) => i.node_id === selectedNode.id)}
                options={{
                  knowledgeBases: knowledgeBases.data ?? [],
                  llmProviders: projectProviders.data?.llm ?? llmProviders.data ?? [],
                  secrets: secrets.data ?? [],
                  mcpServers: mcpServers.data,
                }}
                onConfigChange={(field, value) => store.updateConfig(selectedNode.id, field, value)}
                onLabelChange={(label) => store.updateLabel(selectedNode.id, label)}
                onRemove={() => store.removeNode(selectedNode.id)}
              />
            </div>
          ) : null}
        </div>

        {issues.some((i) => !i.node_id) ? (
          <ul
            role="alert"
            className="max-h-28 overflow-y-auto border-t border-danger/40 bg-danger/5 px-3 py-2 text-sm"
          >
            {issues
              .filter((i) => !i.node_id)
              .map((issue, i) => (
                <li
                  key={`${issue.code}-${i}`}
                  className={issue.severity === "error" ? "text-danger" : "text-warning"}
                >
                  {issue.message}
                </li>
              ))}
          </ul>
        ) : null}

        {activeRunId ? (
          <section
            aria-label="Run trace"
            className="max-h-[45%] min-h-48 overflow-y-auto border-t border-border bg-surface p-3"
          >
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Run trace</h2>
              <div className="flex gap-2">
                <Button variant="ghost" size="sm" asChild>
                  <Link to={`/projects/${projectId}/runs/${activeRunId}`}>Open run</Link>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Close run trace"
                  onClick={() => setActiveRunId(null)}
                >
                  <X />
                </Button>
              </div>
            </div>
            <RunTracePanel
              trace={trace}
              nodeOrder={nodes.map((n) => n.id)}
              nodeLabels={nodeLabels}
            />
          </section>
        ) : null}
      </div>

      <RunInputsDialog
        key={runDialogOpen ? "open" : "closed"}
        open={runDialogOpen}
        onOpenChange={setRunDialogOpen}
        inputNodes={inputNodes}
        pending={runFlow.isPending || update.isPending}
        onSubmit={(inputs) => void startRun(inputs)}
      />
      <VersionsDialog
        open={versionsOpen}
        onOpenChange={setVersionsOpen}
        projectId={projectId}
        flowId={flowId}
        dirty={dirty}
        onRestored={onRestored}
      />
    </FlowEditorContext.Provider>
  );
}
