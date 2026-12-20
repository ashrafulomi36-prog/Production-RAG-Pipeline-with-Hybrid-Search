"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Eye, FileText, Lock, MessageSquare, Search } from "lucide-react";
import { ChatPanel } from "@/components/chat/chat-panel";
import { Brand } from "@/components/layout/brand";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { SearchPanel } from "@/components/search/search-panel";
import { SourceDock } from "@/components/workspace/source-viewer";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { buttonVariants } from "@/components/ui/button";
import { getDemoQuestions, type DemoManifest, type DemoQuestion } from "@/lib/api";
import { fileTypeOf } from "@/lib/format";
import { cn } from "@/lib/utils";

const STEPS = ["Pick a question", "Read the answer", "Click a citation"];

export function DemoWorkspace() {
  const { documents, openSource, error, loaded } = useWorkspace();
  const [manifest, setManifest] = useState<DemoManifest | null>(null);
  const [tab, setTab] = useState<"ask" | "search">("ask");

  useEffect(() => {
    let active = true;
    getDemoQuestions().then(
      (result) => active && setManifest(result),
      () => {}, // the chat still works with generic examples
    );
    return () => {
      active = false;
    };
  }, []);

  const byFile = useMemo(() => new Map(manifest?.documents.map((d) => [d.file, d])), [manifest]);

  // Questions for the documents in scope; with no scope, a few from each document.
  const suggest = useMemo(
    () => (filenames: string[]): DemoQuestion[] => {
      if (!manifest) return [];
      if (filenames.length > 0) return filenames.flatMap((name) => byFile.get(name)?.questions ?? []).slice(0, 8);
      return manifest.documents.flatMap((d) => d.questions.slice(0, 2)).slice(0, 8);
    },
    [manifest, byFile],
  );

  return (
    <div className="flex">
    <div className="mx-auto flex min-h-dvh w-full min-w-0 max-w-5xl flex-col gap-5 px-4 py-4 md:py-6">
      <header className="flex items-center gap-3">
        <Brand />
        <span className="inline-flex items-center gap-1 rounded-full bg-accent px-2.5 py-1 text-xs text-accent-foreground">
          <Lock className="size-3" aria-hidden /> Read-only demo
        </span>
        <span className="ml-auto flex items-center gap-1">
          <ThemeToggle />
          <Link href="/login" className={buttonVariants({ variant: "outline", size: "sm" })}>Sign in</Link>
        </span>
      </header>

      <ol className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-muted-foreground">
        {STEPS.map((step, i) => (
          <li key={step} className="flex items-center gap-2">
            <span className="flex size-5 items-center justify-center rounded-full bg-accent text-[11px] font-semibold text-accent-foreground">{i + 1}</span>
            {step}
          </li>
        ))}
      </ol>

      {!loaded && (
        <p className="text-sm text-muted-foreground" role="status">Loading the sample documents…</p>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error} Make sure the API is running, then reload this page.
        </p>
      )}
      {loaded && !error && documents.length === 0 && (
        <p className="text-sm text-muted-foreground">
          The sample documents have not been loaded on this server yet. An administrator can add
          them with “python -m app.seed_demo”.
        </p>
      )}

      <ul className="flex gap-3 overflow-x-auto pb-1" aria-label="Sample documents">
        {documents.map((item) => {
          const meta = byFile.get(item.original_filename);
          const searchable = item.index?.status === "completed";
          return (
            <li key={item.id} className="w-56 shrink-0 rounded-2xl border bg-card p-3">
              <div className="flex items-start gap-2">
                <FileText className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
                <p dir="auto" className="line-clamp-2 flex-1 text-sm font-medium">{meta?.title ?? item.original_filename}</p>
              </div>
              <div className="mt-2 flex items-center justify-between gap-2 text-xs">
                <span className="truncate rounded-full bg-muted px-2 py-0.5 text-muted-foreground">{meta?.badge ?? item.file_type.toUpperCase()}</span>
                <span className="flex items-center gap-2">
                  <span className={cn("size-2 rounded-full", searchable ? "bg-success" : "bg-warning animate-pulse")} title={searchable ? "Searchable" : "Still being prepared"} />
                  <button
                    type="button"
                    aria-label={`Preview ${item.original_filename}`}
                    onClick={() => openSource({ documentId: item.id, filename: item.original_filename, fileType: fileTypeOf(item.original_filename), page: 1, passage: null })}
                    className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <Eye className="size-4" aria-hidden />
                  </button>
                </span>
              </div>
            </li>
          );
        })}
      </ul>

      <div className="flex gap-1 rounded-xl bg-muted p-1 text-sm" role="tablist" aria-label="Demo mode">
        {([["ask", "Ask", MessageSquare], ["search", "Search", Search]] as const).map(([id, label, Icon]) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={cn("flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-1.5 transition-colors", tab === id ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground")}
          >
            <Icon className="size-4" aria-hidden /> {label}
          </button>
        ))}
      </div>

      <div className="flex flex-1 flex-col" role="tabpanel">
        {tab === "ask" ? <ChatPanel suggest={suggest} /> : <SearchPanel />}
      </div>
      <p className="text-center text-xs text-muted-foreground">
        Shared demo: questions are limited per visitor. Answers use only these sample documents.
      </p>
    </div>
    <SourceDock />
    </div>
  );
}
