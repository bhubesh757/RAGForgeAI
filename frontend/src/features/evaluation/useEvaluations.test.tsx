import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { createQueryClient } from "@/app/queryClient";
import { makeRun } from "@/features/evaluation/testFixtures";
import { useEvalRun, useEvalRuns } from "@/hooks/useEvaluations";
import { json, mockApi } from "@/test/utils";
import type { EvalRunStatus } from "@/types/evaluation";

const POLL_MS = 25;

function wrapper({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={createQueryClient()}>{children}</QueryClientProvider>;
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

describe("evaluation run polling", () => {
  it("polls a run while queued/running and stops once it is terminal", async () => {
    const statuses: EvalRunStatus[] = ["queued", "running", "succeeded"];
    let call = 0;
    const { calls } = mockApi({
      "GET /projects/p1/eval-runs/r1": () => {
        const status = statuses[Math.min(call, statuses.length - 1)];
        call += 1;
        return json(makeRun({ status, completed: status === "succeeded" ? 2 : 0 }));
      },
    });
    const { result } = renderHook(() => useEvalRun("p1", "r1", { pollMs: POLL_MS }), { wrapper });

    await waitFor(() => expect(result.current.data?.status).toBe("succeeded"));
    const afterTerminal = calls.length;
    expect(afterTerminal).toBe(3);
    await pause(POLL_MS * 6);
    expect(calls.length).toBe(afterTerminal);
  });

  it("polls the runs list only while some run is active", async () => {
    let call = 0;
    const { calls } = mockApi({
      "GET /projects/p1/eval-runs": ({ url }) => {
        expect(url.searchParams.get("dataset_id")).toBe("ds1");
        call += 1;
        const status: EvalRunStatus = call < 2 ? "running" : "cancelled";
        return json({ items: [makeRun({ status }), makeRun({ id: "r0" })] });
      },
    });
    const { result } = renderHook(() => useEvalRuns("p1", "ds1", { pollMs: POLL_MS }), {
      wrapper,
    });
    await waitFor(() => expect(result.current.data?.[0].status).toBe("cancelled"));
    const settled = calls.length;
    await pause(POLL_MS * 6);
    expect(calls.length).toBe(settled);
  });
});
