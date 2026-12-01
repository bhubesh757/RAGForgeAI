/**
 * TypeScript mirror of the backend contracts in `docs/contracts.md`,
 * `backend/app/runtime/events.py`, `backend/app/nodes/contract.py`,
 * `backend/app/nodes/values.py` and `backend/app/flows/schema.py`.
 * Keep this file in sync with those sources; it contains types only.
 */

export type UUID = string;
export type ISODateTime = string;
export type JsonObject = Record<string, unknown>;

export interface ListResponse<T> {
  items: T[];
}

/* ---------- Errors ---------- */

export interface ErrorBody {
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
  request_id?: string | null;
}

export interface ErrorEnvelope {
  error: ErrorBody;
}

/* ---------- Auth ---------- */

export interface User {
  id: UUID;
  email: string;
  display_name: string;
  organization_id: UUID;
  created_at: ISODateTime;
}

export interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest extends LoginRequest {
  display_name: string;
}

/* ---------- Projects ---------- */

export interface Project {
  id: UUID;
  name: string;
  description: string;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface ProjectInput {
  name: string;
  description?: string;
}

export interface ProjectOverview {
  project: Project;
  counts: { knowledge_bases: number; documents: number; flows: number; runs: number };
  recent_runs: RunSummary[];
  /** v0.5 Getting started checklist (computed from rows; absent on older servers). */
  onboarding?: OnboardingState;
}

/** Getting started checklist flags (Contract O). */
export interface OnboardingState {
  documents_indexed: boolean;
  playground_asked: boolean;
  flow_run: boolean;
  evaluation_run: boolean;
  deployment_created: boolean;
  share_enabled: boolean;
}

/* ---------- Knowledge bases ---------- */

export interface KnowledgeBase {
  id: UUID;
  project_id: UUID;
  name: string;
  description: string;
  embedding_provider: string;
  embedding_model: string;
  embedding_dimension: number;
  chunk_size: number;
  chunk_overlap: number;
  document_count: number;
  chunk_count: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface KnowledgeBaseCreateInput {
  name: string;
  description?: string;
  chunk_size?: number;
  chunk_overlap?: number;
  embedding_provider?: string;
}

export interface EmbeddingProvider {
  id: string;
  display_name: string;
  model: string;
  dimension: number;
  configured: boolean;
  local_demo: boolean;
}

export interface LlmProvider {
  id: string;
  display_name: string;
  models: string[];
  default_model: string;
  configured: boolean;
  local_demo: boolean;
}

export type DocumentStatus = "queued" | "processing" | "indexed" | "failed" | "deleted";

export interface KbDocument {
  id: UUID;
  knowledge_base_id: UUID;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: DocumentStatus;
  error_message: string | null;
  metadata: JsonObject;
  chunk_count: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  indexed_at: ISODateTime | null;
  /** v0.5: set when the document was imported from a website source. */
  source_id?: UUID | null;
  source_url?: string | null;
}

export interface Chunk {
  id: UUID;
  document_id: UUID;
  chunk_index: number;
  content: string;
  char_start: number;
  char_end: number;
  metadata: JsonObject;
}

export type MetadataFilter = Record<string, string | number | boolean>;

export interface SearchRequest {
  query: string;
  top_k?: number;
  score_threshold?: number;
  metadata_filter?: MetadataFilter;
}

export interface RetrievedChunk {
  chunk_id: UUID;
  document_id: UUID;
  knowledge_base_id: UUID;
  document_name: string;
  chunk_index: number;
  content: string;
  score: number;
  metadata: JsonObject;
}

export interface RetrievalResult {
  query: string;
  top_k: number;
  score_threshold: number;
  chunks: RetrievedChunk[];
}

/** A chat message in a rendered prompt (`PromptValue.messages`). */
export interface PromptMessage {
  role: string;
  content: string;
}

export interface CitationSource {
  label: number;
  chunk_id: UUID;
  document_id: UUID;
  document_name: string;
  chunk_index: number;
  score: number;
  excerpt: string;
  /** v0.5: page URL when the document came from a website source. */
  source_url?: string | null;
}

/* ---------- Node types ---------- */

export type PortType = "text" | "knowledge_base" | "retrieval" | "prompt" | "answer" | "any";

export type NodeCategory =
  | "input_output"
  | "knowledge"
  | "retrieval"
  | "prompts"
  | "models"
  | "logic"
  | "transform"
  | "orchestration"
  | "tools";

export interface PortSpec {
  name: string;
  type: PortType;
  label: string;
  required: boolean;
  description: string;
}

/** Subset of JSON Schema produced by Pydantic that the config form understands. */
export interface JsonSchema {
  type?: string | string[];
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  const?: unknown;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  minLength?: number;
  maxLength?: number;
  format?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  additionalProperties?: boolean | JsonSchema;
  anyOf?: JsonSchema[];
  oneOf?: JsonSchema[];
  allOf?: JsonSchema[];
  items?: JsonSchema;
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
}

export interface NodeDefinition {
  type: string;
  version: number;
  display_name: string;
  category: NodeCategory;
  description: string;
  inputs: PortSpec[];
  outputs: PortSpec[];
  config_schema: JsonSchema;
  timeout_seconds: number | null;
  max_retries: number;
  secret_config_fields: string[];
  ui: JsonObject;
}

export type ValidationSeverity = "error" | "warning";

export interface ValidationIssue {
  code: string;
  message: string;
  severity: ValidationSeverity;
  node_id: string | null;
  edge_id: string | null;
  field: string | null;
}

export interface ValidationResponse {
  valid: boolean;
  issues: ValidationIssue[];
}

/* ---------- Flows ---------- */

export interface Position {
  x: number;
  y: number;
}

export interface FlowNode {
  id: string;
  type: string;
  config: JsonObject;
  label?: string | null;
  position: Position;
  ui?: JsonObject;
}

export interface FlowEdge {
  id: string;
  source: string;
  source_port: string;
  target: string;
  target_port: string;
}

export interface FlowGraph {
  schema_version: 1;
  nodes: FlowNode[];
  edges: FlowEdge[];
  viewport: Record<string, number>;
}

export interface FlowSummary {
  id: UUID;
  name: string;
  description: string;
  latest_version: number;
  node_count: number;
  updated_at: ISODateTime;
}

export interface Flow {
  id: UUID;
  project_id: UUID;
  name: string;
  description: string;
  graph: FlowGraph;
  latest_version: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface FlowCreateInput {
  name: string;
  description?: string;
  graph?: FlowGraph;
}

export interface FlowUpdateInput {
  name?: string;
  description?: string;
  graph?: FlowGraph;
}

export interface FlowVersion {
  id: UUID;
  flow_id: UUID;
  version: number;
  graph: FlowGraph;
  note: string;
  created_by: UUID | null;
  created_at: ISODateTime;
}

/* ---------- Runs ---------- */

export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type NodeRunStatus =
  "pending" | "running" | "succeeded" | "failed" | "skipped" | "cancelled";
export type RunSource = "flow" | "playground";

export interface RunError {
  code: string;
  message: string;
}

export interface RunMetrics {
  duration_ms?: number | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  cost_usd?: number | null;
}

export interface Run {
  id: UUID;
  project_id: UUID;
  flow_id: UUID | null;
  flow_version: number | null;
  source: RunSource;
  status: RunStatus;
  inputs: JsonObject;
  outputs: JsonObject | null;
  error: RunError | null;
  metrics: RunMetrics;
  created_at: ISODateTime;
  started_at: ISODateTime | null;
  finished_at: ISODateTime | null;
}

export type RunSummary = Run;

export interface NodeLog {
  ts: ISODateTime;
  level: string;
  message: string;
}

export interface NodeRun {
  node_id: string;
  node_type: string;
  status: NodeRunStatus;
  inputs: JsonObject | null;
  outputs: JsonObject | null;
  error: RunError | null;
  metrics: RunMetrics & { provider?: string | null; model?: string | null };
  logs: NodeLog[];
  attempts: number;
  duration_ms: number | null;
  started_at: ISODateTime | null;
  finished_at: ISODateTime | null;
}

export interface RunDetail extends Run {
  node_runs: NodeRun[];
}

export interface RunCreateInput {
  inputs: Record<string, string>;
  version?: number;
}

export type RunEventType =
  | "run.queued"
  | "run.started"
  | "run.succeeded"
  | "run.failed"
  | "run.cancelled"
  | "node.started"
  | "node.succeeded"
  | "node.failed"
  | "node.skipped"
  | "node.cancelled"
  | "node.log";

export interface RunEvent {
  run_id: UUID;
  sequence: number;
  timestamp: ISODateTime;
  type: RunEventType;
  node_id: string | null;
  status: string | null;
  payload: JsonObject;
  error: RunError | null;
  metrics: RunMetrics | null;
}

/** `node.log` event payload. */
export interface NodeLogPayload {
  level: string;
  message: string;
}

/* ---------- Playground ---------- */

export type NoAnswerBehavior = "refuse" | "answer_anyway";

export interface PlaygroundConfig {
  top_k?: number;
  score_threshold?: number;
  metadata_filter?: MetadataFilter;
  system_prompt?: string;
  prompt_template?: string;
  llm_provider?: string;
  model?: string;
  /** Personal key ID or project secret NAME; omit for automatic resolution. */
  credential?: string;
  temperature?: number;
  max_tokens?: number;
  no_answer_behavior?: NoAnswerBehavior;
}

export interface PlaygroundSession {
  id: UUID;
  project_id: UUID;
  title: string;
  knowledge_base_id: UUID | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface PlaygroundSessionInput {
  title?: string;
  knowledge_base_id?: UUID;
}

export type MessageStatus = "pending" | "complete" | "failed";
export type FeedbackRating = 1 | -1 | null;

export interface PlaygroundMessage {
  id: UUID;
  role: "user" | "assistant";
  content: string;
  status: MessageStatus;
  run_id: UUID | null;
  citations: CitationSource[];
  config: PlaygroundConfig;
  feedback: FeedbackRating;
  created_at: ISODateTime;
  /** v0.5 lexical groundedness of the answer (null when there is no answer or context). */
  grounding?: Grounding | null;
}

/** Lexical groundedness heuristic (Contract P). */
export interface Grounding {
  score: number;
  label: "grounded" | "partial" | "not_grounded";
  method: "lexical";
}

export interface AskInput {
  question: string;
  knowledge_base_id: UUID;
  config: PlaygroundConfig;
}

export interface AskResponse {
  user_message: PlaygroundMessage;
  assistant_message: PlaygroundMessage;
  run: Run;
}

/* ---------- Provider credentials (Contract S) ---------- */

export type CredentialSource = "personal_key" | "project_secret" | "server" | null;

/** A personal key summary embedded in a project provider entry. */
export interface PersonalKeySummary {
  id: UUID;
  label: string;
  preview: string;
  is_default: boolean;
}

/**
 * Provider entry from `GET /projects/{id}/providers`: `configured` reflects personal keys,
 * project secrets and the built-in server key.
 */
export interface ProjectLlmProvider extends LlmProvider {
  credential_source: CredentialSource;
  /** A built-in server key is available (e.g. RAGForge's Gemini). */
  builtin?: boolean;
  /** The signed-in user's personal keys for this provider. */
  personal_keys?: PersonalKeySummary[];
}

export interface ProjectEmbeddingProvider extends EmbeddingProvider {
  credential_source: CredentialSource;
  builtin?: boolean;
  personal_keys?: PersonalKeySummary[];
}

/* ---------- Personal LLM keys (`/me/llm-keys`) ---------- */

export type LlmKeyProvider = "gemini" | "anthropic" | "openai";

export interface LlmKey {
  id: UUID;
  provider: LlmKeyProvider;
  label: string;
  /** "••••abcd" or "" — the key itself is never returned. */
  preview: string;
  is_default: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  last_used_at: ISODateTime | null;
}

export interface LlmKeyCreateInput {
  provider: LlmKeyProvider;
  label: string;
  api_key: string;
  is_default?: boolean;
}

export interface LlmKeyUpdateInput {
  label?: string;
  api_key?: string;
  is_default?: boolean;
}

/* ---------- Secrets (Contract S) ---------- */

export interface Secret {
  id: UUID;
  name: string;
  description: string;
  /** "••••abcd" or "" — the value itself is never returned. */
  preview: string;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  last_used_at: ISODateTime | null;
}

export interface SecretCreateInput {
  name: string;
  value: string;
  description?: string;
}

export interface SecretUpdateInput {
  value?: string;
  description?: string;
}

/* ---------- API keys (Contract D) ---------- */

export type ApiKeyScope = "invoke" | "mcp";

export interface ApiKey {
  id: UUID;
  name: string;
  prefix: string;
  scopes: ApiKeyScope[];
  created_at: ISODateTime;
  last_used_at: ISODateTime | null;
  revoked_at: ISODateTime | null;
  /** v0.5 per-key override in requests/minute (null = server default). */
  rate_limit_per_minute?: number | null;
}

export interface ApiKeyCreateInput {
  name: string;
  scopes?: ApiKeyScope[];
}

export interface ApiKeyCreated {
  api_key: ApiKey;
  /** Full token, returned only once. */
  token: string;
}

/* ---------- Deployments (Contract D) ---------- */

export type DeploymentStatus = "active" | "paused";

export interface Deployment {
  id: UUID;
  name: string;
  slug: string;
  flow_id: UUID;
  flow_version_id: UUID;
  flow_version_number: number;
  status: DeploymentStatus;
  invoke_url: string;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  last_invoked_at: ISODateTime | null;
  invocation_count: number;
}

export interface DeploymentCreateInput {
  flow_id: UUID;
  name: string;
  slug?: string;
  flow_version_id?: UUID;
}

export interface DeploymentUpdateInput {
  status?: DeploymentStatus;
  flow_version_id?: UUID;
  name?: string;
}

/* ---------- MCP (Contract D) ---------- */

export interface McpConnection {
  url: string;
  claude_code_command: string;
  claude_desktop_config: JsonObject;
}

export interface McpTool {
  name: string;
  description: string;
  input_schema: JsonSchema;
}

export interface McpServer {
  id: UUID;
  name: string;
  url: string;
  header_name: string;
  headers_credential: string | null;
  enabled: boolean;
  tools: McpTool[];
  last_refreshed_at: ISODateTime | null;
  created_at: ISODateTime;
}

export interface McpServerCreateInput {
  name: string;
  url: string;
  headers_credential?: string;
  header_name?: string;
}

export interface McpServerUpdateInput {
  name?: string;
  url?: string;
  headers_credential?: string | null;
  header_name?: string;
  enabled?: boolean;
}

export interface McpRefreshResponse {
  tools: McpTool[];
}

export interface McpCallInput {
  tool: string;
  arguments: JsonObject;
}

/** MCP tool result content block (e.g. `{type: "text", text: "..."}`). */
export interface McpContentBlock {
  type: string;
  text?: string;
  [key: string]: unknown;
}

export interface McpCallResponse {
  content: McpContentBlock[];
  is_error: boolean;
}

/* ---------- Flow templates (Contract T) ---------- */

export interface FlowTemplate {
  id: string;
  name: string;
  description: string;
  tags: string[];
  node_count: number;
}

export interface FlowFromTemplateInput {
  template_id: string;
  name?: string;
  knowledge_base_id?: UUID;
}
