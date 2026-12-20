"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, Eye, FileText, MessageSquare, Search, Sparkles } from "lucide-react";
import { AdminCard } from "@/components/dashboard/admin-card";
import { BackendStatus } from "@/components/dashboard/backend-status";
import { UploadDropzone } from "@/components/documents/upload-dropzone";
import { UploadQueue, type UploadItem } from "@/components/documents/upload-queue";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { uploadDocument } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatBytes, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const ACTIONS = [
  { href: "/chat", label: "Ask AI", icon: MessageSquare },
  { href: "/search", label: "Search", icon: Search },
  { href: "/documents", label: "Documents", icon: FileText },
];

export function Dashboard() {
  const { session } = useAuth();
  const { documents, ready, maxUploadBytes, loaded, reload, openSource } = useWorkspace();
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [busy, setBusy] = useState(false);
  const name = session?.user.email?.split("@")[0] ?? "";
  const recent = documents.slice(0, 5);

  function update(key: string, changes: Partial<UploadItem>) {
    setUploads((current) => current.map((item) => (item.key === key ? { ...item, ...changes } : item)));
  }

  async function upload(files: File[]) {
    setBusy(true);
    const queued = files.map((file) => ({ file, key: crypto.randomUUID() }));
    setUploads(queued.map(({ file, key }) => ({ key, name: file.name, state: "waiting", progress: 0 })));
    for (const { file, key } of queued) {
      if (maxUploadBytes && file.size > maxUploadBytes) {
        update(key, { state: "error", message: `The file is larger than the ${formatBytes(maxUploadBytes)} limit.` });
        continue;
      }
      update(key, { state: "uploading" });
      try {
        const result = await uploadDocument(file, (progress) => update(key, { progress }));
        update(key, result.status === "ready" ? { state: "done", message: "Uploaded. Indexing continues in the background." } : { state: "error", message: result.error_message ?? "Processing failed." });
      } catch (error) {
        update(key, { state: "error", message: error instanceof Error ? error.message : "Upload failed." });
      }
      await reload();
    }
    setBusy(false);
  }

  return (
    <>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="text-2xl font-semibold tracking-tight">
          Welcome{name ? `, ${name}` : ""}
        </h1>
        <BackendStatus />
      </div>

      <AdminCard />

      <ul className="grid gap-3 sm:grid-cols-3">
        {ACTIONS.map(({ href, label, icon: Icon }) => (
          <li key={href}>
            <Link href={href} className="group flex items-center gap-3 rounded-2xl border bg-card p-4 transition-colors hover:border-primary/60 hover:bg-accent/30">
              <span className="flex size-10 items-center justify-center rounded-xl bg-accent text-accent-foreground"><Icon className="size-5" aria-hidden /></span>
              <span className="font-medium">{label}</span>
              <ArrowRight className="ml-auto size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="space-y-3 lg:col-span-3" aria-labelledby="recent">
          <h2 id="recent" className="text-sm font-medium text-muted-foreground">Recent documents</h2>
          {loaded && recent.length === 0 ? (
            <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed p-8 text-center">
              <Sparkles className="size-6 text-primary" aria-hidden />
              <p className="text-sm text-muted-foreground">Nothing here yet. Add a file, or look around first.</p>
              <Link href="/demo" className="text-sm text-primary underline-offset-4 hover:underline">Open the sample documents</Link>
            </div>
          ) : (
            <ul className="divide-y rounded-2xl border bg-card">
              {recent.map((item) => {
                const searchable = item.index?.status === "completed";
                return (
                  <li key={item.id} className="flex items-center gap-3 px-4 py-3">
                    <FileText className="size-4 shrink-0 text-primary" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium" title={item.original_filename}>{item.original_filename}</p>
                      <p className="text-xs text-muted-foreground">{formatDate(item.uploaded_at)}</p>
                    </div>
                    <span className={cn("inline-flex items-center gap-1.5 text-xs", item.status === "failed" ? "text-destructive" : searchable ? "text-success" : "text-muted-foreground")}>
                      <span className={cn("size-2 rounded-full", item.status === "failed" ? "bg-destructive" : searchable ? "bg-success" : "bg-warning animate-pulse")} aria-hidden />
                      {item.status === "failed" ? "Failed" : searchable ? "Searchable" : "Preparing"}
                    </span>
                    <button
                      type="button"
                      aria-label={`Preview ${item.original_filename}`}
                      disabled={item.status !== "ready"}
                      onClick={() => openSource({ documentId: item.id, filename: item.original_filename, fileType: item.file_type, page: 1, passage: null })}
                      className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-40"
                    >
                      <Eye className="size-4" aria-hidden />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {ready.length > 0 && <p className="text-xs text-muted-foreground">{ready.length} ready to search</p>}
        </section>

        <section className="space-y-3 lg:col-span-2" aria-labelledby="quick">
          <h2 id="quick" className="text-sm font-medium text-muted-foreground">Quick upload</h2>
          <UploadDropzone onFiles={upload} disabled={busy} hint="PDF, TXT or Markdown" />
          {uploads.length > 0 && <UploadQueue items={uploads} onClear={() => setUploads([])} />}
        </section>
      </div>
    </>
  );
}
