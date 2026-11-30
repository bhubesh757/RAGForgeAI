/** Code pipeline queries/mutations (contract P) and the live streamed run. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useReducer, useRef, useState } from "react";

import { initialRunState, runReducer } from "@/features/pipelines/runState";
import { queryKeys } from "@/hooks/queryKeys";
import { aiApi } from "@/services/aiApi";
import { deploymentsApi } from "@/services/deploymentsApi";
import { errorMessage } from "@/services/http";
import { streamPipelineRun } from "@/services/pipelineStream";
import { pipelinesApi } from "@/services/pipelinesApi";
import type { GeneratePipelineInput } from "@/types/ai";
import type {
  PipelineCreateInput,
  PipelineRunInput,
  PipelineSpec,
  PipelineUpdateInput,
} from "@/types/pipelines";

export const pipelineKeys = {
  presets: ["pipeline-presets"] as const,
  compile: (spec: PipelineSpec | null) => ["pipelines", "compile", spec] as const,
  list: (projectId: string) => ["projects", projectId, "pipelines"] as const,
};

/** Debounce rapidly changing values (e.g. spec edits before recompiling). */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

export function usePipelinePresets() {
  return useQuery({
    queryKey: pipelineKeys.presets,
    queryFn: pipelinesApi.presets,
    staleTime: Infinity,
  });
}

/** Topology + generated code for a spec (keeps the previous graph while recompiling). */
export function useCompiledPipeline(spec: PipelineSpec | null) {
  return useQuery({
    queryKey: pipelineKeys.compile(spec),
    queryFn: () => pipelinesApi.compile(spec as PipelineSpec),
    enabled: spec !== null,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    retry: false,
  });
}

export function usePipelines(projectId: string) {
  return useQuery({
    queryKey: pipelineKeys.list(projectId),
    queryFn: () => pipelinesApi.list(projectId),
  });
}

export function useCreatePipeline(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: PipelineCreateInput) => pipelinesApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: pipelineKeys.list(projectId) }),
  });
}

export function useUpdatePipeline(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: PipelineUpdateInput }) =>
      pipelinesApi.update(projectId, id, input),
    onSuccess: () => client.invalidateQueries({ queryKey: pipelineKeys.list(projectId) }),
  });
}

export function useDeletePipeline(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => pipelinesApi.remove(projectId, id),
    onSuccess: () => client.invalidateQueries({ queryKey: pipelineKeys.list(projectId) }),
  });
}

export function useGeneratePipeline(projectId: string) {
  return useMutation({
    mutationFn: (input: GeneratePipelineInput) => aiApi.generatePipeline(projectId, input),
  });
}

/** Wrap a saved pipeline in a flow, then deploy that flow. */
export function useDeployPipeline(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ pipelineId, name }: { pipelineId: string; name: string }) => {
      const flow = await pipelinesApi.toFlow(projectId, pipelineId, name);
      const deployment = await deploymentsApi.create(projectId, { flow_id: flow.id, name });
      return { flow, deployment };
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: queryKeys.flows(projectId) });
      void client.invalidateQueries({ queryKey: queryKeys.deployments(projectId) });
    },
  });
}

/** One live streamed pipeline run: reducer state plus start/stop. */
export function usePipelineRun(projectId: string) {
  const [state, dispatch] = useReducer(runReducer, initialRunState);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  const start = useCallback(
    async (body: PipelineRunInput) => {
      controller.current?.abort();
      const current = new AbortController();
      controller.current = current;
      dispatch({ type: "start" });
      try {
        await streamPipelineRun(
          projectId,
          body,
          {
            onEvent: (event) => dispatch({ type: "event", event }),
            onResult: (result) => dispatch({ type: "result", result }),
            onError: (error) => dispatch({ type: "error", message: error.message }),
          },
          current.signal,
        );
      } catch (error) {
        if (current.signal.aborted) return;
        dispatch({ type: "error", message: errorMessage(error) });
      } finally {
        if (controller.current === current) controller.current = null;
      }
    },
    [projectId],
  );

  const stop = useCallback(() => {
    if (!controller.current) return;
    controller.current.abort();
    controller.current = null;
    dispatch({ type: "cancel" });
  }, []);

  const reset = useCallback(() => dispatch({ type: "reset" }), []);

  return { state, start, stop, reset };
}
