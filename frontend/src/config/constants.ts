/**
 * Central frontend configuration. Every tunable value used by the UI lives here.
 * Values that must match backend defaults (`backend/app/core/config.py`) are noted.
 */

const env = import.meta.env;

function readNumberEnv(value: string | undefined, fallback: number): number {
  if (value === undefined || value.trim() === "") return fallback;
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    throw new Error(`Invalid numeric frontend configuration value: ${value}`);
  }
  return parsed;
}

/** Base URL of the versioned API. Dev server proxies `/api` to the backend. */
export const API_BASE_URL: string = (env.VITE_API_BASE_URL as string | undefined) ?? "/api/v1";

/** Matches `RAGFORGE_MAX_UPLOAD_BYTES` default; the server remains the authority. */
export const MAX_UPLOAD_BYTES: number = readNumberEnv(
  env.VITE_MAX_UPLOAD_BYTES as string | undefined,
  25 * 1024 * 1024,
);

/** Matches `allowed_upload_extensions` in backend config. */
export const ALLOWED_UPLOAD_EXTENSIONS = [
  ".pdf",
  ".txt",
  ".md",
  ".markdown",
  ".docx",
  ".csv",
] as const;

/** Key used to persist the access token in browser storage. */
export const AUTH_TOKEN_STORAGE_KEY = "ragforge.access_token";

/** Header used for request correlation (echoed by the backend). */
export const REQUEST_ID_HEADER = "X-Request-ID";

/** Poll interval while any document is queued/processing. */
export const DOCUMENT_POLL_INTERVAL_MS = 2000;

/** Poll interval for a playground message that is still pending (fallback to the stream). */
export const PENDING_MESSAGE_POLL_INTERVAL_MS = 2000;

/** SSE reconnection policy for run streams. */
export const RUN_STREAM_MAX_RECONNECTS = 5;
export const RUN_STREAM_RECONNECT_BASE_DELAY_MS = 500;
export const RUN_STREAM_RECONNECT_MAX_DELAY_MS = 8000;

/** Query cache defaults. */
export const QUERY_STALE_TIME_MS = 15_000;
export const QUERY_RETRY_COUNT = 1;

/** Retrieval defaults (match backend `default_top_k`, `max_top_k`, `default_score_threshold`). */
export const DEFAULT_TOP_K = 5;
export const MAX_TOP_K = 50;
export const DEFAULT_SCORE_THRESHOLD = 0;

/** Chunking defaults (match backend `default_chunk_size`, `default_chunk_overlap`). */
export const DEFAULT_CHUNK_SIZE = 1000;
export const DEFAULT_CHUNK_OVERLAP = 150;
export const MIN_CHUNK_SIZE = 100;
export const MAX_CHUNK_SIZE = 8000;
export const MAX_CHUNK_OVERLAP = 2000;

/** Generation limits (match backend `default_temperature` bounds and output token limit). */
export const MIN_TEMPERATURE = 0;
export const MAX_TEMPERATURE = 2;
export const MAX_OUTPUT_TOKENS = 64000;

/** Flow editor. */
export const MAX_UNDO_HISTORY = 100;
export const FLOW_EXPORT_FILE_SUFFIX = ".ragforge-flow.json";
export const FLOW_SCHEMA_VERSION = 1 as const;
/** Pixel offset between nodes added from the palette without drag-and-drop. */
export const PALETTE_INSERT_OFFSET = 40;
/** Data-transfer MIME type used when dragging palette items onto the canvas. */
export const PALETTE_DRAG_MIME = "application/x-ragforge-node-type";

/** Node type IDs the UI treats specially (registry IDs from `docs/contracts.md`). */
export const NODE_TYPE_INPUT = "core.input";

/** Config field names that get a data-backed picker instead of a free-text input. */
export const KNOWLEDGE_BASE_CONFIG_FIELD = "knowledge_base_id";
export const LLM_PROVIDER_CONFIG_FIELD = "provider";
export const LLM_MODEL_CONFIG_FIELD = "model";

/** Max characters rendered in JSON trace previews. */
export const JSON_PREVIEW_MAX_CHARS = 20_000;
