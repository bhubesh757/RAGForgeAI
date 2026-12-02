/** v0.5 website sources and audit events (docs/v0.5-plan.md, Contracts S and K). */

import type { ISODateTime, JsonObject, UUID } from "@/types/api";

export type WebSourceKind = "page" | "sitemap" | "crawl";
export type WebSourceStatus = "idle" | "syncing" | "failed";

export interface SyncReport {
  added: number;
  updated: number;
  unchanged: number;
  removed: number;
  failed: number;
}

export interface KbSource {
  id: UUID;
  knowledge_base_id: UUID;
  kind: WebSourceKind;
  url: string;
  max_pages: number;
  status: WebSourceStatus;
  page_count: number;
  last_synced_at: ISODateTime | null;
  last_error: { code: string; message: string } | null;
  last_report: SyncReport | null;
  created_at: ISODateTime;
}

export interface KbSourceCreateInput {
  kind: WebSourceKind;
  url: string;
  max_pages?: number;
}

export interface AuditEvent {
  id: UUID;
  action: string;
  target_type: string;
  target_id: string | null;
  actor_email: string | null;
  ip: string | null;
  created_at: ISODateTime;
  metadata: JsonObject;
}
