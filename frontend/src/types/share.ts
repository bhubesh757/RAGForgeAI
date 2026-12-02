/** v0.5 public chat, share settings and deployment conversations (docs/v0.5-plan.md, Contract P). */

import type { Grounding, ISODateTime, UUID } from "@/types/api";

/** Owner view of a deployment's share config. */
export interface Share {
  deployment_id: UUID;
  public_id: string;
  enabled: boolean;
  title: string;
  welcome_message: string;
  starter_questions: string[];
  accent_color: string;
  rate_limit_per_min: number;
  daily_message_cap: number;
  usage_today: { messages: number; cap: number };
  rotated_at: ISODateTime | null;
  updated_at: ISODateTime;
}

/** `PUT /share` body (every field optional; the first PUT creates the share). */
export interface ShareUpdateInput {
  enabled?: boolean;
  title?: string;
  welcome_message?: string;
  starter_questions?: string[];
  accent_color?: string;
  rate_limit_per_min?: number;
  daily_message_cap?: number;
}

/** Citation as returned by the public chat (no chunk ids, no scores). */
export interface PublicCitation {
  n: number;
  title: string;
  source_url: string | null;
  snippet: string;
}

/** Reply to `POST /public/chat/{public_id}/messages`. */
export interface ChatReply {
  conversation_id: UUID;
  message_id: UUID;
  status: "succeeded" | "failed";
  answer: string | null;
  citations: PublicCitation[];
  grounding: Grounding | null;
  demo: boolean;
  error: { code: string; message: string } | null;
}

/** Branding returned by `GET /public/chat/{public_id}`. */
export interface PublicChatConfig {
  title: string;
  welcome_message: string;
  starter_questions: string[];
  accent_color: string;
}

/** One stored message (owner view has run_id and feedback; the public view omits them). */
export interface ConversationMessage {
  id: UUID;
  role: "user" | "assistant";
  content: string;
  citations: PublicCitation[];
  grounding: Grounding | null;
  feedback?: 1 | -1 | null;
  run_id?: UUID | null;
  created_at: ISODateTime;
}

/** Public `GET /public/chat/{public_id}/conversations/{cid}`. */
export interface PublicConversation {
  conversation_id: UUID;
  messages: ConversationMessage[];
}

/** Owner conversation summary. */
export interface ConversationSummary {
  id: UUID;
  channel: "share" | "api";
  external_user: string | null;
  message_count: number;
  preview: string;
  created_at: ISODateTime;
  last_message_at: ISODateTime;
}

export interface ConversationPage {
  items: ConversationSummary[];
  total: number;
}

export interface ConversationDetail {
  conversation: ConversationSummary;
  messages: ConversationMessage[];
}
