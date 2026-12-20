"use client";

import { Suspense } from "react";
import Link from "next/link";
import { Search, SquarePen } from "lucide-react";
import { Brand } from "@/components/layout/brand";
import { SidebarNav } from "@/components/layout/sidebar-nav";
import { UserMenu } from "@/components/layout/user-menu";
import { ChatHistory } from "@/components/history/chat-history";
import { PALETTE_EVENT } from "@/components/layout/command-palette";

/** Everything in the left column, shared by the desktop sidebar and the phone drawer. */
export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="px-1 pt-1"><Brand href="/dashboard" /></div>
      <Link
        href="/chat"
        onClick={onNavigate}
        className="group flex items-center gap-2 rounded-xl bg-primary px-3 py-2.5 text-sm font-medium text-primary-foreground shadow-sm outline-none transition hover:brightness-110 focus-visible:ring-2 focus-visible:ring-ring"
      >
        <SquarePen className="size-4" aria-hidden /> New chat
      </Link>
      <button
        type="button"
        onClick={() => window.dispatchEvent(new Event(PALETTE_EVENT))}
        className="flex items-center gap-2 rounded-xl border bg-card/40 px-3 py-2 text-sm text-muted-foreground outline-none transition hover:bg-card focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Search className="size-4" aria-hidden /> Search
        <kbd className="ml-auto rounded border bg-muted px-1.5 font-mono text-[10px]">Ctrl K</kbd>
      </button>
      <SidebarNav onNavigate={onNavigate} />
      <div className="-mx-1 flex min-h-0 flex-1 flex-col border-t pt-1">
        <Suspense fallback={null}>
          <ChatHistory onNavigate={onNavigate} />
        </Suspense>
      </div>
      <UserMenu />
    </div>
  );
}
