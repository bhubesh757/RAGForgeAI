/** State of one visitor's public chat: restore, send with memory, feedback and friendly failures. */

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { PUBLIC_CHAT_TIMEOUT_MS, PUBLIC_CHAT_WAKING_UP_MS } from "@/config/constants";
import { conversationStore } from "@/features/publicChat/conversationStore";
import { describeChatFailure } from "@/features/publicChat/chatErrors";
import { ApiError } from "@/services/http";
import { publicChatApi } from "@/services/publicChatApi";
import type { Grounding } from "@/types/api";
import type { ChatReply, ConversationMessage, PublicCitation } from "@/types/share";

export interface ChatItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: PublicCitation[];
  grounding: Grounding | null;
  demo: boolean;
  failed: boolean;
  feedback: 1 | -1 | null;
}

let localCounter = 0;
const localId = () => `local-${++localCounter}`;

function fromStored(m: ConversationMessage): ChatItem {
  return {
    id: m.id,
    role: m.role,
    content: m.content,
    citations: m.citations ?? [],
    grounding: m.grounding ?? null,
    demo: false,
    failed: false,
    feedback: null,
  };
}

function fromReply(reply: ChatReply): ChatItem {
  const failed = reply.status !== "succeeded" || reply.answer === null;
  return {
    id: reply.message_id,
    role: "assistant",
    content: failed
      ? (reply.error?.message ?? "The assistant could not answer that. Please try again.")
      : (reply.answer ?? ""),
    citations: failed ? [] : reply.citations,
    grounding: failed ? null : reply.grounding,
    demo: reply.demo,
    failed,
    feedback: null,
  };
}

export function usePublicChat(publicId: string) {
  const config = useQuery({
    queryKey: ["public-chat", publicId],
    queryFn: ({ signal }) => publicChatApi.config(publicId, signal),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 1,
    staleTime: Infinity,
  });
  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [pending, setPending] = useState(false);
  const [wakingUp, setWakingUp] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const conversationId = useRef<string | null>(conversationStore.get(publicId));

  // Continue the stored conversation after a reload; a stale id is forgotten silently.
  useEffect(() => {
    const stored = conversationId.current;
    if (!stored) return;
    let cancelled = false;
    publicChatApi
      .conversation(publicId, stored)
      .then((conversation) => {
        if (!cancelled) setMessages(conversation.messages.map(fromStored));
      })
      .catch(() => {
        if (cancelled) return;
        conversationId.current = null;
        conversationStore.clear(publicId);
      });
    return () => {
      cancelled = true;
    };
  }, [publicId]);

  const forgetConversation = useCallback(() => {
    conversationId.current = null;
    conversationStore.clear(publicId);
  }, [publicId]);

  const newChat = useCallback(() => {
    forgetConversation();
    setMessages([]);
    setNotice(null);
  }, [forgetConversation]);

  /** Send a message; resolves to false when the text should go back into the composer. */
  const send = useCallback(
    async (text: string): Promise<boolean> => {
      const message = text.trim();
      if (!message || pending) return false;
      const userItem: ChatItem = {
        id: localId(),
        role: "user",
        content: message,
        citations: [],
        grounding: null,
        demo: false,
        failed: false,
        feedback: null,
      };
      setMessages((items) => [...items, userItem]);
      setPending(true);
      setNotice(null);
      const controller = new AbortController();
      const wakeTimer = window.setTimeout(() => setWakingUp(true), PUBLIC_CHAT_WAKING_UP_MS);
      const abortTimer = window.setTimeout(() => controller.abort(), PUBLIC_CHAT_TIMEOUT_MS);
      const attempt = () =>
        publicChatApi.send(publicId, message, conversationId.current, controller.signal);
      try {
        let reply: ChatReply;
        try {
          reply = await attempt();
        } catch (error) {
          // A forgotten or pruned conversation answers 404: retry once as a new conversation.
          if (error instanceof ApiError && error.status === 404 && conversationId.current) {
            forgetConversation();
            reply = await attempt();
          } else {
            throw error;
          }
        }
        conversationId.current = reply.conversation_id;
        conversationStore.set(publicId, reply.conversation_id);
        setMessages((items) => [...items, fromReply(reply)]);
        return true;
      } catch (error) {
        const failure = describeChatFailure(error);
        setMessages((items) => items.filter((item) => item.id !== userItem.id));
        if (failure.kind === "unavailable") {
          setUnavailable(true);
        } else {
          if (failure.kind === "conversation_reset") forgetConversation();
          setNotice(failure.message);
        }
        return false;
      } finally {
        window.clearTimeout(wakeTimer);
        window.clearTimeout(abortTimer);
        setPending(false);
        setWakingUp(false);
      }
    },
    [pending, publicId, forgetConversation],
  );

  const rate = useCallback(
    async (messageId: string, rating: 1 | -1) => {
      setMessages((items) =>
        items.map((item) => (item.id === messageId ? { ...item, feedback: rating } : item)),
      );
      try {
        await publicChatApi.feedback(publicId, messageId, rating);
      } catch {
        setMessages((items) =>
          items.map((item) => (item.id === messageId ? { ...item, feedback: null } : item)),
        );
        setNotice("Your feedback could not be saved.");
      }
    },
    [publicId],
  );

  const configMissing = config.error instanceof ApiError && config.error.status === 404;
  return {
    config,
    messages,
    pending,
    wakingUp,
    notice,
    unavailable: unavailable || configMissing,
    send,
    rate,
    newChat,
  };
}
