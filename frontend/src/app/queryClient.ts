import { QueryClient } from "@tanstack/react-query";

import { QUERY_RETRY_COUNT, QUERY_STALE_TIME_MS } from "@/config/constants";
import { ApiError } from "@/services/http";

/** Retry only transient failures (network/5xx); 4xx answers will not change on retry. */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < QUERY_RETRY_COUNT;
}

/** Create the app's query client (a fresh one per test). */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: QUERY_STALE_TIME_MS, retry: shouldRetry },
      mutations: { retry: false },
    },
  });
}
