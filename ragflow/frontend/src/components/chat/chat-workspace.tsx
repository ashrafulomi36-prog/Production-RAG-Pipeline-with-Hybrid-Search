"use client";

import { useSearchParams } from "next/navigation";
import { ChatPanel } from "@/components/chat/chat-panel";

/** The chat screen: which saved chat to show comes from the address (`/chat?c=<id>`). */
export function ChatWorkspace() {
  const id = useSearchParams().get("c");
  return <ChatPanel conversationId={id} tall />;
}
