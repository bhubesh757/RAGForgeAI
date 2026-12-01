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

/** localStorage key for the theme preference (also read by the inline script in index.html). */
export const THEME_STORAGE_KEY = "ragforge-theme";
/** Duration of the color cross-fade when switching theme. */
export const THEME_TRANSITION_MS = 200;

/** Config field names for orchestration/tool node pickers (backend Contract T / D). */
export const KNOWLEDGE_BASE_IDS_CONFIG_FIELD = "knowledge_base_ids";
export const MCP_SERVER_IDS_CONFIG_FIELD = "mcp_server_ids";
export const MCP_SERVER_ID_CONFIG_FIELD = "server_id";
export const MCP_TOOL_CONFIG_FIELD = "tool";
export const CREDENTIAL_CONFIG_FIELD = "credential";
/** Node types whose `server_id` field refers to an MCP server. */
export const NODE_TYPE_MCP_TOOL = "tools.mcp_tool";
export const NODE_TYPE_AGENT = "orchestration.agent";

/** Secret names (match backend regex in Contract S). */
export const SECRET_NAME_PATTERN = /^[A-Z][A-Z0-9_]{0,63}$/;
/** Deployment slugs (match backend regex in Contract D). */
export const DEPLOYMENT_SLUG_PATTERN = /^[a-z0-9-]{3,48}$/;
/** API key scopes (Contract D). */
export const API_KEY_SCOPES = ["invoke", "mcp"] as const;
/** How long the "Copied" confirmation stays visible. */
export const COPY_FEEDBACK_MS = 1500;

/** Providers that accept personal LLM keys (backend `KEY_PROVIDERS`). */
export const LLM_KEY_PROVIDERS = [
  { id: "gemini", label: "Google Gemini" },
  { id: "anthropic", label: "Anthropic" },
  { id: "openai", label: "OpenAI" },
] as const;
/** Route of the personal LLM keys page. */
export const ACCOUNT_API_KEYS_PATH = "/account/api-keys";

/* ---------- v0.5: public chat, share, website sources, onboarding ---------- */

/** Public chat message length (matches backend `public_chat_max_message_chars`). */
export const PUBLIC_CHAT_MAX_MESSAGE_CHARS = 2000;
/** Client timeout for one public chat answer (covers a Render cold start). */
export const PUBLIC_CHAT_TIMEOUT_MS = 90_000;
/** After this long without an answer the public chat says the server is waking up. */
export const PUBLIC_CHAT_WAKING_UP_MS = 3000;
/** localStorage key prefix for the public chat conversation id (one per public id). */
export const PUBLIC_CHAT_STORAGE_PREFIX = "ragforge.chat.";
/** Share settings bounds (match backend Contract P and `public_chat_*` settings). */
export const SHARE_TITLE_MAX = 80;
export const SHARE_WELCOME_MAX = 500;
export const SHARE_MAX_STARTERS = 4;
export const SHARE_STARTER_MAX = 120;
export const SHARE_MIN_RATE_PER_MIN = 1;
export const SHARE_MAX_RATE_PER_MIN = 60;
export const SHARE_DEFAULT_RATE_PER_MIN = 30;
export const SHARE_MIN_DAILY_CAP = 1;
export const SHARE_MAX_DAILY_CAP = 2000;
export const SHARE_DEFAULT_DAILY_CAP = 200;
export const SHARE_DEFAULT_ACCENT = "#4f46e5";
/** Accent colors must be `#rrggbb` (validated before they reach inline styles). */
export const HEX_COLOR_PATTERN = /^#[0-9a-fA-F]{6}$/;
/** Conversations listed per page in the owner transcript viewer. */
export const CONVERSATIONS_PAGE_SIZE = 50;

/** Website sources (match backend `web_source_*` settings). */
export const WEB_SOURCE_MAX_PAGES = 20;
export const WEB_SOURCE_DEFAULT_PAGES = 10;
export const SOURCE_POLL_INTERVAL_MS = 2000;

/** localStorage key prefix for a dismissed Getting started checklist (per project). */
export const ONBOARDING_DISMISSED_PREFIX = "ragforge.onboarding.dismissed.";
/** Playground suggestions shown in an empty session. */
export const PLAYGROUND_STARTER_QUESTIONS = [
  "What topics do these documents cover?",
  "Summarize the key points in three bullets.",
] as const;
/** API key rate-limit override bounds (match backend `api_key_max_rate_per_min`). */
export const API_KEY_MAX_RATE_PER_MIN = 600;
/** Audit events loaded on the Settings page. */
export const AUDIT_EVENTS_LIMIT = 100;
