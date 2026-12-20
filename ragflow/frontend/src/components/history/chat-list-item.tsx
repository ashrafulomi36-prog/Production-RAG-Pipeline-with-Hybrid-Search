"use client";

import { useState } from "react";
import Link from "next/link";
import { Menu } from "@base-ui/react/menu";
import { Check, MoreHorizontal, Pencil, Pin, PinOff, Trash2, X } from "lucide-react";
import { useConversations } from "@/components/history/conversations-provider";
import type { Conversation } from "@/lib/chat-store";
import { cn } from "@/lib/utils";

const itemClass =
  "flex w-full cursor-default items-center gap-2 rounded-md px-2 py-1.5 text-sm outline-none select-none data-highlighted:bg-accent data-highlighted:text-accent-foreground";

export function ChatListItem({
  chat,
  active,
  onNavigate,
  onActive,
}: {
  chat: Conversation;
  active: boolean;
  onNavigate?: () => void;
  onActive?: (id: string) => void;
}) {
  const { rename, pin, remove } = useConversations();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const [title, setTitle] = useState(chat.title);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setError(null);
    try {
      await action();
      setMode("view");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong.");
    }
  }

  if (mode === "rename") {
    return (
      <form
        className="flex items-center gap-1 px-1"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim()) void run(() => rename(chat.id, title));
        }}
      >
        <input
          autoFocus
          dir="auto"
          value={title}
          maxLength={120}
          aria-label="Chat name"
          onChange={(event) => setTitle(event.target.value)}
          onKeyDown={(event) => event.key === "Escape" && setMode("view")}
          className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        <button type="submit" aria-label="Save name" className="rounded-md p-1.5 hover:bg-muted"><Check className="size-4" aria-hidden /></button>
        <button type="button" aria-label="Cancel" onClick={() => setMode("view")} className="rounded-md p-1.5 hover:bg-muted"><X className="size-4" aria-hidden /></button>
      </form>
    );
  }

  if (mode === "delete") {
    return (
      <div className="space-y-1.5 rounded-lg bg-destructive/10 px-2 py-2 text-xs" role="alertdialog" aria-label="Delete this chat?">
        <p className="truncate">Delete “{chat.title}”?</p>
        {error && <p role="alert" className="text-destructive">{error}</p>}
        <div className="flex gap-1.5">
          <button type="button" onClick={() => void run(() => remove(chat.id))} className="rounded-md bg-destructive px-2 py-1 text-white">Delete</button>
          <button type="button" onClick={() => setMode("view")} className="rounded-md px-2 py-1 hover:bg-muted">Cancel</button>
        </div>
      </div>
    );
  }

  return (
    <div className={cn("group/item relative flex items-center rounded-lg transition-colors", active ? "bg-sidebar-accent text-sidebar-accent-foreground" : "hover:bg-sidebar-accent/60")}>
      <Link
        href={`/chat?c=${chat.id}`}
        onClick={() => {
          onActive?.(chat.id);
          onNavigate?.();
        }}
        aria-current={active ? "page" : undefined}
        title={chat.title}
        dir="auto"
        className="min-w-0 flex-1 truncate rounded-lg px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {chat.title}
      </Link>
      <Menu.Root>
        <Menu.Trigger
          aria-label={`Options for ${chat.title}`}
          className="mr-1 rounded-md p-1 text-muted-foreground opacity-100 outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring md:opacity-0 md:group-hover/item:opacity-100 md:focus-visible:opacity-100 md:data-popup-open:opacity-100"
        >
          <MoreHorizontal className="size-4" aria-hidden />
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Positioner sideOffset={4} align="start" className="z-50">
            <Menu.Popup className="min-w-40 rounded-lg border bg-popover p-1 text-popover-foreground shadow-lg">
              <Menu.Item className={itemClass} onClick={() => void run(() => pin(chat.id, !chat.pinned))}>
                {chat.pinned ? <PinOff className="size-4" aria-hidden /> : <Pin className="size-4" aria-hidden />}
                {chat.pinned ? "Unpin" : "Pin"}
              </Menu.Item>
              <Menu.Item className={itemClass} onClick={() => { setTitle(chat.title); setMode("rename"); }}>
                <Pencil className="size-4" aria-hidden /> Rename
              </Menu.Item>
              <Menu.Item className={cn(itemClass, "text-destructive")} onClick={() => setMode("delete")}>
                <Trash2 className="size-4" aria-hidden /> Delete
              </Menu.Item>
            </Menu.Popup>
          </Menu.Positioner>
        </Menu.Portal>
      </Menu.Root>
    </div>
  );
}
