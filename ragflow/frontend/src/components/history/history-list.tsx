"use client";

import { useState } from "react";
import { MessageSquare, Search } from "lucide-react";
import { ChatListItem } from "@/components/history/chat-list-item";
import { useConversations } from "@/components/history/conversations-provider";
import { EmptyState } from "@/components/layout/empty-state";
import { Input } from "@/components/ui/input";
import { filterByTitle, groupByRecency } from "@/lib/chat-util";

/** Every saved chat, grouped by when it was last used, with a title filter. */
export function HistoryList() {
  const { items, loaded, problem } = useConversations();
  const [text, setText] = useState("");
  const pinned = filterByTitle(items, text).filter((c) => c.pinned);
  const groups = groupByRecency(filterByTitle(items, text).filter((c) => !c.pinned));

  return (
    <div className="flex flex-col gap-4">
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input dir="auto" value={text} onChange={(e) => setText(e.target.value)} placeholder="Search your chats" aria-label="Search your chats" className="h-10 pl-9" />
      </div>
      {problem && <p role="alert" className="text-sm text-warning">{problem}</p>}
      {loaded && !problem && items.length === 0 && (
        <EmptyState icon={MessageSquare} title="No chats yet" description="Ask a question and it is saved here." />
      )}
      {pinned.length > 0 && (
        <section aria-label="Pinned" className="space-y-1">
          <h2 className="px-1 text-xs font-medium text-muted-foreground">Pinned</h2>
          <ul className="space-y-0.5">{pinned.map((c) => <li key={c.id}><ChatListItem chat={c} active={false} /></li>)}</ul>
        </section>
      )}
      {groups.map((group) => (
        <section key={group.label} aria-label={group.label} className="space-y-1">
          <h2 className="px-1 text-xs font-medium text-muted-foreground">{group.label}</h2>
          <ul className="space-y-0.5">{group.items.map((c) => <li key={c.id}><ChatListItem chat={c} active={false} /></li>)}</ul>
        </section>
      ))}
    </div>
  );
}
