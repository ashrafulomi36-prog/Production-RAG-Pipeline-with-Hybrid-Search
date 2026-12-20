"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Dialog } from "@base-ui/react/dialog";
import { useTheme } from "next-themes";
import {
  CornerDownLeft,
  FileText,
  LogOut,
  MessageSquare,
  Moon,
  Search,
  SquarePen,
  type LucideIcon,
} from "lucide-react";
import { useConversations } from "@/components/history/conversations-provider";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { useAuth } from "@/lib/auth";
import { NAV_ITEMS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

export const PALETTE_EVENT = "ragflow:palette";

interface Entry {
  id: string;
  group: "Actions" | "Chats" | "Documents";
  label: string;
  icon: LucideIcon;
  run: () => void;
}

/** Ctrl/Cmd+K: jump to a chat or document, start a chat, switch theme. */
export function CommandPalette() {
  const router = useRouter();
  const { resolvedTheme, setTheme } = useTheme();
  const { signOut } = useAuth();
  const { items } = useConversations();
  const { ready, openSource } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const toggle = () => setOpen((v) => !v);
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(PALETTE_EVENT, toggle);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(PALETTE_EVENT, toggle);
    };
  }, []);

  const entries = useMemo<Entry[]>(() => {
    const go = (path: string) => () => router.push(path);
    return [
      { id: "new", group: "Actions", label: "New chat", icon: SquarePen, run: go("/chat") },
      ...NAV_ITEMS.map((item) => ({ id: item.href, group: "Actions" as const, label: `Go to ${item.label}`, icon: item.icon, run: go(item.href) })),
      { id: "theme", group: "Actions", label: "Switch theme", icon: Moon, run: () => setTheme(resolvedTheme === "dark" ? "light" : "dark") },
      { id: "out", group: "Actions", label: "Sign out", icon: LogOut, run: () => void signOut() },
      ...items.map((c) => ({ id: `c-${c.id}`, group: "Chats" as const, label: c.title, icon: MessageSquare, run: go(`/chat?c=${c.id}`) })),
      ...ready.map((d) => ({
        id: `d-${d.id}`,
        group: "Documents" as const,
        label: d.original_filename,
        icon: FileText,
        run: () => openSource({ documentId: d.id, filename: d.original_filename, fileType: d.file_type, page: 1, passage: null }),
      })),
    ];
  }, [items, ready, router, openSource, resolvedTheme, setTheme, signOut]);

  const shown = useMemo(() => {
    const needle = text.trim().toLowerCase();
    return (needle ? entries.filter((e) => e.label.toLowerCase().includes(needle)) : entries).slice(0, 40);
  }, [entries, text]);

  function choose(entry: Entry | undefined) {
    if (!entry) return;
    setOpen(false);
    entry.run();
  }

  let lastGroup = "";
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) { setText(""); setIndex(0); }
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm transition-opacity data-ending-style:opacity-0 data-starting-style:opacity-0" />
        <Dialog.Popup className="fixed top-[14vh] left-1/2 z-50 w-[min(38rem,92vw)] -translate-x-1/2 overflow-hidden rounded-2xl border bg-popover text-popover-foreground shadow-2xl outline-none transition data-ending-style:scale-95 data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
          <Dialog.Title className="sr-only">Search chats, documents and actions</Dialog.Title>
          <div className="flex items-center gap-3 border-b px-4">
            <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden />
            <input
              autoFocus
              dir="auto"
              value={text}
              placeholder="Search chats, documents and actions"
              aria-label="Search"
              onChange={(e) => { setText(e.target.value); setIndex(0); }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, shown.length - 1)); }
                if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
                if (e.key === "Enter" && !e.nativeEvent.isComposing) { e.preventDefault(); choose(shown[index]); }
              }}
              className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
            <kbd className="rounded border bg-muted px-1.5 font-mono text-[10px] text-muted-foreground">Esc</kbd>
          </div>
          <ul role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto p-2">
            {shown.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted-foreground">Nothing matches.</li>}
            {shown.map((entry, i) => {
              const heading = entry.group !== lastGroup ? entry.group : null;
              lastGroup = entry.group;
              const Icon = entry.icon;
              return (
                <li key={entry.id} role="presentation">
                  {heading && <p className="px-3 pt-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{heading}</p>}
                  <button
                    type="button"
                    role="option"
                    aria-selected={i === index}
                    onMouseMove={() => setIndex(i)}
                    onClick={() => choose(entry)}
                    className={cn("flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm outline-none", i === index && "bg-accent text-accent-foreground")}
                  >
                    <Icon className="size-4 shrink-0" aria-hidden />
                    <span dir="auto" className="min-w-0 flex-1 truncate">{entry.label}</span>
                    {i === index && <CornerDownLeft className="size-3.5 shrink-0 opacity-60" aria-hidden />}
                  </button>
                </li>
              );
            })}
          </ul>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
