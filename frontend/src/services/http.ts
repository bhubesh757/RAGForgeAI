/**
 * Low-level HTTP client for the RAGForge API: base URL, auth header, JSON
 * encoding, and normalization of the standard error envelope into `ApiError`.
 */

import { API_BASE_URL, REQUEST_ID_HEADER } from "@/config/constants";
import type { ErrorEnvelope } from "@/types/api";
import { tokenStorage } from "@/services/tokenStorage";

/** Error raised for every non-2xx response or network failure. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown> | null;
  readonly requestId: string | null;

  constructor(options: {
    status: number;
    code: string;
    message: string;
    details?: Record<string, unknown> | null;
    requestId?: string | null;
  }) {
    super(options.message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code;
    this.details = options.details ?? null;
    this.requestId = options.requestId ?? null;
  }
}

/** Status code used for network failures (no HTTP response). */
export const NETWORK_ERROR_STATUS = 0;

type UnauthorizedListener = () => void;
let unauthorizedListener: UnauthorizedListener | null = null;

/** Register a callback invoked when the API answers 401 (expired/invalid token). */
export function onUnauthorized(listener: UnauthorizedListener | null): void {
  unauthorizedListener = listener;
}

function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return (
    typeof error === "object" &&
    error !== null &&
    typeof (error as { code?: unknown }).code === "string" &&
    typeof (error as { message?: unknown }).message === "string"
  );
}

/** Convert a failed `Response` into an `ApiError`, reading the error envelope when present. */
export async function toApiError(response: Response): Promise<ApiError> {
  const headerRequestId = response.headers.get(REQUEST_ID_HEADER);
  const body: unknown = await response.json().catch(() => null);
  if (isErrorEnvelope(body)) {
    return new ApiError({
      status: response.status,
      code: body.error.code,
      message: body.error.message,
      details: body.error.details ?? null,
      requestId: body.error.request_id ?? headerRequestId,
    });
  }
  return new ApiError({
    status: response.status,
    code: "http_error",
    message: `Request failed with status ${response.status}.`,
    requestId: headerRequestId,
  });
}

/** Build an absolute API URL with optional query parameters (undefined values are skipped). */
export function apiUrl(path: string, query?: Record<string, string | number | undefined>): string {
  const url = `${API_BASE_URL}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

/** Headers carrying the bearer token when the user is signed in. */
export function authHeaders(): Record<string, string> {
  const token = tokenStorage.get();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | undefined>;
  signal?: AbortSignal;
}

/** Perform a request and return the raw successful `Response`. */
export async function rawRequest(path: string, options: RequestOptions = {}): Promise<Response> {
  const { method = "GET", body, query, signal } = options;
  const headers: Record<string, string> = { Accept: "application/json", ...authHeaders() };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(apiUrl(path, query), { method, headers, body: payload, signal });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError({
      status: NETWORK_ERROR_STATUS,
      code: "network_error",
      message: "Could not reach the RAGForge API. Check that the backend is running.",
    });
  }

  if (!response.ok) {
    const error = await toApiError(response);
    if (response.status === 401) unauthorizedListener?.();
    throw error;
  }
  return response;
}

/** Perform a request and parse the JSON body (returns `undefined` for 204). */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await rawRequest(path, options);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Human-readable message for any thrown value. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.requestId ? `${error.message} (request ${error.requestId})` : error.message;
  }
  if (error instanceof Error) return error.message;
  return "Unexpected error.";
}
