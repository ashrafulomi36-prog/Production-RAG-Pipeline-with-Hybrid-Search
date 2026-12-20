"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { ChevronDown, Database, ListFilter, MessageSquare } from "lucide-react";
import { ChatListItem } from "@/components/history/chat-list-item";
import { useConversations } from "@/components/history/conversations-provider";
import { filterByTitle } from "@/lib/chat-util";
import { cn } from "@/lib/utils";

const RECENT = 8;

function Heading({
  label,
  open,
  onToggle,
  action,
}: {
  label: string;
  open: boolean;
  onToggle: () => void;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between px-3 pt-3 pb-1">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex items-center gap-1 rounded-md text-xs font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        {label}
        <ChevronDown className={cn("size-3.5 transition-transform", !open && "-rotate-90")} aria-hidden />
      </button>
      {action}
    </div>
  );
}

/** The sidebar's saved chats: pinned first, then recent, like ChatGPT. */
export function ChatHistory({ onNavigate }: { onNavigate?: () => void }) {
  const { items, loaded, problem, setupNeeded } = useConversations();
  const pathname = usePathname();
  const active = useSearchParams().get("c");
  const [pinnedOpen, setPinnedOpen] = useState(true);
  const [recentOpen, setRecentOpen] = useState(true);
  const [filtering, setFiltering] = useState(false);
  const [text, setText] = useState("");

  const shown = filterByTitle(items, text);
  const pinned = shown.filter((c) => c.pinned);
  const recent = shown.filter((c) => !c.pinned);
  const visible = text ? recent : recent.slice(0, RECENT);
  const onChat = pathname === "/chat";

  const row = (chat: (typeof items)[number]) => (
    <li key={chat.id}>
      <ChatListItem chat={chat} active={onChat && active === chat.id} onNavigate={onNavigate} />
    </li>
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto" aria-label="Saved chats">
      {problem && (
        <div role="status" className="m-2 flex gap-2 rounded-lg bg-warning/10 p-2.5 text-xs text-warning">
          <Database className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span>{setupNeeded ? "Chat history is not set up yet. Run the SQL migration in Supabase." : problem}</span>
        </div>
      )}

      {pinned.length > 0 && (
        <>
          <Heading label="Pinned" open={pinnedOpen} onToggle={() => setPinnedOpen((v) => !v)} />
          {pinnedOpen && <ul className="space-y-0.5 px-1">{pinned.map(row)}</ul>}
        </>
      )}

      <Heading
        label="Chats"
        open={recentOpen}
        onToggle={() => setRecentOpen((v) => !v)}
        action={
          <button
            type="button"
            aria-label="Filter chats"
            aria-pressed={filtering}
            onClick={() => { setFiltering((v) => !v); setText(""); }}
            className={cn("rounded-md p-1 text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring", filtering && "bg-muted text-foreground")}
          >
            <ListFilter className="size-4" aria-hidden />
          </button>
        }
      />
      {filtering && (
        <div className="px-3 pb-1">
          <input
            autoFocus
            dir="auto"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Filter by title"
            aria-label="Filter chats by title"
            className="h-8 w-full rounded-md border bg-background px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>
      )}
      {recentOpen && (
        <>
          {!loaded && !problem && <p className="px-3 py-2 text-xs text-muted-foreground">Loading…</p>}
          {loaded && !problem && items.length === 0 && (
            <p className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground"><MessageSquare className="size-3.5" aria-hidden />Your chats will appear here.</p>
          )}
          {text && shown.length === 0 && <p className="px-3 py-2 text-xs text-muted-foreground">No chats match.</p>}
          <ul className="space-y-0.5 px-1">{visible.map(row)}</ul>
          {!text && items.length > 0 && (
            <Link href="/history" onClick={onNavigate} className="mx-3 mt-1 mb-2 w-fit rounded-md px-1 py-1 text-sm text-muted-foreground underline-offset-4 outline-none hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring">
              View all
            </Link>
          )}
        </>
      )}
    </div>
  );
}
