import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { RetrievedChunkList } from "@/features/knowledge/RetrievedChunkList";
import { inspectRun } from "@/features/playground/runInspection";
import { RunTracePanel } from "@/features/runs/RunTracePanel";
import type { LiveRunTrace } from "@/hooks/useRuns";

/** Retrieved chunks, rendered prompt and full trace for one playground answer. */
export function RunInspector({ projectId, trace }: { projectId: string; trace: LiveRunTrace }) {
  const inspection = trace.detail ? inspectRun(trace.detail) : null;
  return (
    <Tabs defaultValue="retrieval" className="flex flex-col">
      <TabsList>
        <TabsTrigger value="retrieval">Retrieved</TabsTrigger>
        <TabsTrigger value="prompt">Prompt</TabsTrigger>
        <TabsTrigger value="trace">Trace</TabsTrigger>
      </TabsList>
      <TabsContent value="retrieval" className="pt-3">
        {inspection?.retrieval ? (
          <>
            <p className="mb-2 text-xs text-muted-foreground">
              top_k {inspection.retrieval.top_k} · threshold {inspection.retrieval.score_threshold}
            </p>
            <RetrievedChunkList chunks={inspection.retrieval.chunks} />
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            Retrieval output is available once the retriever node finishes.
          </p>
        )}
      </TabsContent>
      <TabsContent value="prompt" className="space-y-3 pt-3">
        {inspection?.prompt ? (
          <>
            {inspection.prompt.noContext ? (
              <p className="text-xs text-warning">
                No context passed the threshold; the no-answer behavior applied.
              </p>
            ) : null}
            <section>
              <h4 className="mb-1 text-xs font-semibold">System</h4>
              <pre className="rounded-md bg-muted p-2 text-xs whitespace-pre-wrap">
                {inspection.prompt.system}
              </pre>
            </section>
            {inspection.prompt.messages.map((m, i) => (
              <section key={`${m.role}-${i}`}>
                <h4 className="mb-1 text-xs font-semibold">{m.role}</h4>
                <pre className="max-h-72 overflow-auto rounded-md bg-muted p-2 text-xs whitespace-pre-wrap">
                  {m.content}
                </pre>
              </section>
            ))}
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            The rendered prompt is available once the prompt node finishes.
          </p>
        )}
      </TabsContent>
      <TabsContent value="trace" className="pt-3">
        <RunTracePanel trace={trace} />
        {trace.detail ? (
          <Button variant="ghost" size="sm" asChild className="mt-2">
            <Link to={`/projects/${projectId}/runs/${trace.detail.id}`}>Open full run page</Link>
          </Button>
        ) : null}
      </TabsContent>
    </Tabs>
  );
}
