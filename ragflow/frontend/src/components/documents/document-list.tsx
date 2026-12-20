import { Eye, FileCode, FileText, Trash2 } from "lucide-react";
import { IndexProgress } from "@/components/documents/index-progress";
import { OcrStatus } from "@/components/documents/ocr-status";
import { Button } from "@/components/ui/button";
import type { DocumentItem } from "@/lib/api";
import type { OcrProgress } from "@/lib/ocr";
import { formatBytes, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUS = {
  ready: { label: "Ready", dot: "bg-success" },
  processing: { label: "Processing", dot: "bg-warning animate-pulse" },
  failed: { label: "Failed", dot: "bg-destructive" },
} as const;

function details(item: DocumentItem): string {
  const parts = [item.file_type.toUpperCase(), formatBytes(item.file_size)];
  if (item.page_count !== null) {
    parts.push(`${item.page_count} ${item.page_count === 1 ? "page" : "pages"}`);
  }
  parts.push(formatDate(item.uploaded_at));
  return parts.join(" · ");
}

export function DocumentList({
  items,
  onDelete,
  onRetry,
  onRunOcr,
  onPreview,
  ocrMode,
  ocrProgress,
}: {
  items: DocumentItem[];
  onDelete: (item: DocumentItem) => void;
  onRetry: (item: DocumentItem) => void;
  onRunOcr: (item: DocumentItem) => void;
  onPreview: (item: DocumentItem) => void;
  ocrMode?: "server" | "browser" | "off";
  ocrProgress?: Record<string, OcrProgress>;
}) {
  return (
    <ul className="grid gap-3" aria-label="Documents">
      {items.map((item) => {
        const Icon = item.file_type === "md" ? FileCode : FileText;
        const status = STATUS[item.status];
        const searchable = item.index?.status === "completed";
        return (
          <li key={item.id} className="flex items-start gap-3 rounded-2xl border bg-card p-4">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Icon className="size-5" aria-hidden />
            </span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <p className="truncate font-medium" title={item.original_filename}>{item.original_filename}</p>
              <p className="text-xs text-muted-foreground">{details(item)}</p>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                <span className="inline-flex items-center gap-1.5">
                  <span className={cn("size-2 rounded-full", status.dot)} aria-hidden />
                  {status.label}
                </span>
                {item.status === "ready" && (
                  <span className={cn("inline-flex items-center gap-1.5", searchable ? "text-success" : "text-muted-foreground")}>
                    <span className={cn("size-2 rounded-full", searchable ? "bg-success" : "bg-muted-foreground/50")} aria-hidden />
                    {searchable ? "Searchable" : "Not searchable yet"}
                  </span>
                )}
              </div>
              {item.error_message && <p className="text-xs text-destructive">{item.error_message}</p>}
              {item.status === "ready" && !!item.pages_without_text && (
                <p className="text-xs text-muted-foreground">
                  No text found on {item.pages_without_text} of {item.page_count} pages.
                </p>
              )}
              {item.index && <IndexProgress item={item} onRetry={onRetry} />}
              <OcrStatus item={item} onRun={onRunOcr} mode={ocrMode} progress={ocrProgress?.[item.id] ?? null} />
            </div>
            <div className="flex shrink-0 gap-1">
              <Button variant="ghost" size="icon-sm" aria-label={`Preview ${item.original_filename}`} disabled={item.status !== "ready"} onClick={() => onPreview(item)}>
                <Eye aria-hidden />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label={`Delete ${item.original_filename}`} disabled={item.status === "processing"} onClick={() => onDelete(item)}>
                <Trash2 aria-hidden />
              </Button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
