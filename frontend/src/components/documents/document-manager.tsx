"use client";

import { useEffect, useMemo, useState } from "react";
import { FileText, RefreshCw, Search } from "lucide-react";
import { DeleteDocumentDialog } from "@/components/documents/delete-document-dialog";
import { DocumentList } from "@/components/documents/document-list";
import { UploadDropzone } from "@/components/documents/upload-dropzone";
import { UploadQueue, type UploadItem } from "@/components/documents/upload-queue";
import { EmptyState } from "@/components/layout/empty-state";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  getIndexStatus,
  indexDocument,
  ocrApi,
  runOcr,
  uploadDocument,
  type DocumentItem,
} from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { ocrInBrowser, type OcrProgress } from "@/lib/ocr";
import { cn } from "@/lib/utils";

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

const FILTERS = [
  { id: "all", label: "All" },
  { id: "ready", label: "Ready" },
  { id: "processing", label: "Processing" },
  { id: "failed", label: "Failed" },
] as const;

export function DocumentManager() {
  const { api, documents, ocrMode, total, maxUploadBytes, loaded, error: loadError, reload, openSource } = useWorkspace();
  const [ocrProgress, setOcrProgress] = useState<Record<string, OcrProgress>>({});
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<DocumentItem | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [stalled, setStalled] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("all");

  const indexing = documents.some((item) => item.index?.status === "pending" || item.index?.status === "indexing");
  const reading = documents.some((item) => item.ocr?.status === "pending" || item.ocr?.status === "running");

  // Poll only while there is indexing or OCR work to watch.
  useEffect(() => {
    if (!indexing && !reading) return;
    const timer = setInterval(() => {
      void reload();
      getIndexStatus().then(
        (status) =>
          setStalled(
            status.model_available
              ? status.problem
              : "The embedding model is not installed. Run “python -m app.download_model” in the backend folder.",
          ),
        () => setStalled(null), // the list request reports connection problems
      );
    }, 2000);
    return () => clearInterval(timer);
  }, [indexing, reading, reload]);

  async function retry(item: DocumentItem) {
    setNotice(null);
    try {
      await indexDocument(item.id);
    } catch (error) {
      setNotice(message(error));
    }
    await reload();
  }

  async function readWithOcr(item: DocumentItem) {
    setNotice(null);
    try {
      if (ocrMode === "browser") {
        // Read the pages on this device, then the server rebuilds and re-indexes the document.
        await ocrInBrowser({
          id: item.id,
          api: ocrApi("/api/documents"),
          fetchFile: () => api.fetchFile(item.id),
          onProgress: (progress) => setOcrProgress((current) => ({ ...current, [item.id]: progress })),
        });
      } else {
        await runOcr(item.id);
      }
    } catch (error) {
      setNotice(message(error));
    } finally {
      setOcrProgress((current) => Object.fromEntries(Object.entries(current).filter(([key]) => key !== item.id)));
    }
    await reload();
  }

  function update(key: string, changes: Partial<UploadItem>) {
    setUploads((current) => current.map((item) => (item.key === key ? { ...item, ...changes } : item)));
  }

  // One file at a time keeps memory use low on the server.
  async function upload(files: File[]) {
    setBusy(true);
    setNotice(null);
    const queued = files.map((file) => ({ file, key: crypto.randomUUID() }));
    setUploads(queued.map(({ file, key }) => ({ key, name: file.name, state: "waiting", progress: 0 })));

    for (const { file, key } of queued) {
      // Early feedback only; the server enforces the limit itself.
      if (maxUploadBytes && file.size > maxUploadBytes) {
        update(key, { state: "error", message: `The file is larger than the ${formatBytes(maxUploadBytes)} limit.` });
        continue;
      }
      update(key, { state: "uploading" });
      try {
        const result = await uploadDocument(file, (progress) => update(key, { progress }));
        update(
          key,
          result.status === "ready"
            ? { state: "done", message: "Uploaded and processed." }
            : { state: "error", message: result.error_message ?? "Processing failed." },
        );
      } catch (error) {
        update(key, { state: "error", message: message(error) });
      }
      await reload();
    }
    setBusy(false);
  }

  const visible = useMemo(() => {
    const needle = text.trim().toLowerCase();
    return documents.filter(
      (item) =>
        (filter === "all" || item.status === filter) &&
        (!needle || item.original_filename.toLowerCase().includes(needle)),
    );
  }, [documents, text, filter]);

  const limit = maxUploadBytes ? ` Up to ${formatBytes(maxUploadBytes)} each.` : "";

  return (
    <>
      <UploadDropzone
        onFiles={upload}
        disabled={busy}
        hint={`PDF, TXT or Markdown.${limit} Scanned (image-only) PDFs are not supported.`}
      />
      {uploads.length > 0 && <UploadQueue items={uploads} onClear={() => setUploads([])} />}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Filter by name" aria-label="Filter documents by name" className="pl-9" />
        </div>
        <div className="flex items-center gap-1.5" role="group" aria-label="Filter by status">
          {FILTERS.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              aria-pressed={filter === id}
              onClick={() => setFilter(id)}
              className={cn("rounded-full border px-3 py-1 text-xs transition-colors", filter === id ? "border-primary bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted")}
            >
              {label}
            </button>
          ))}
          <Button variant="ghost" size="icon" aria-label="Refresh" onClick={() => void reload()}>
            <RefreshCw aria-hidden />
          </Button>
        </div>
      </div>

      <p className="text-sm text-muted-foreground" role="status">
        {notice}
        {!notice && total > 0 && (total > documents.length ? `Showing the newest ${documents.length} of ${total} documents` : `${total} ${total === 1 ? "document" : "documents"}`)}
      </p>

      {loadError && <p role="alert" className="text-sm text-destructive">{loadError}</p>}
      {indexing && stalled && <p role="alert" className="text-sm text-destructive">Indexing is waiting: {stalled}</p>}
      {!loaded && <p className="text-sm text-muted-foreground">Loading documents…</p>}
      {loaded && documents.length === 0 && !loadError && (
        <div className="rounded-2xl border bg-card/40">
          <EmptyState icon={FileText} title="No documents yet" description="Drop a PDF, text or Markdown file above to get started." />
        </div>
      )}
      {documents.length > 0 && visible.length === 0 && <p className="text-sm text-muted-foreground">Nothing matches.</p>}
      {visible.length > 0 && (
        <DocumentList
          items={visible}
          onRetry={(item) => void retry(item)}
          onRunOcr={(item) => void readWithOcr(item)}
          onDelete={(item) => { setNotice(null); setPending(item); }}
          ocrMode={ocrMode}
          ocrProgress={ocrProgress}
          onPreview={(item) => openSource({ documentId: item.id, filename: item.original_filename, fileType: item.file_type, page: 1, passage: null })}
        />
      )}
      {pending && (
        <DeleteDocumentDialog
          item={pending}
          onClose={() => setPending(null)}
          onDeleted={(item) => {
            setPending(null);
            setNotice(`Deleted “${item.original_filename}”.`);
            void reload();
          }}
        />
      )}
    </>
  );
}
