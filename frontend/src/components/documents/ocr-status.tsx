import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { DocumentItem } from "@/lib/api";
import type { OcrProgress } from "@/lib/ocr";

/** Optional OCR for a PDF whose Bengali text could not be read as stored. */
export function OcrStatus({
  item,
  onRun,
  mode = "server",
  progress = null,
}: {
  item: DocumentItem;
  onRun: (item: DocumentItem) => void;
  /** Where OCR runs. "browser" reads the pages on this device. */
  mode?: "server" | "browser" | "off";
  /** Live progress while this browser is reading the pages. */
  progress?: OcrProgress | null;
}) {
  const ocr = item.ocr;
  if (!ocr || mode === "off") return null;
  const { status, damaged_pages: total, done_pages: done, error_message } = ocr;
  const pages = `${total} ${total === 1 ? "page" : "pages"}`;
  const here = mode === "browser";

  if (progress) {
    return (
      <p className="flex items-center gap-2 text-xs text-muted-foreground" role="status">
        <Loader2 className="size-3.5 animate-spin" aria-hidden />
        Reading page {progress.page} on this device ({progress.done} of {progress.total} done). Keep this tab open.
      </p>
    );
  }

  const idle = status === "offered" || status === "failed" || (here && (status === "running" || status === "pending"));
  if (idle) {
    const failed = status === "failed";
    const resume = here && (status === "running" || status === "pending");
    return (
      <div className={`flex flex-wrap items-center gap-2 text-xs ${failed ? "text-destructive" : "text-muted-foreground"}`}>
        <span>
          {failed
            ? (error_message ?? "OCR failed.")
            : resume
              ? `OCR was started on ${pages} but is not running.`
              : `Bengali text looks damaged on ${pages}.`}
        </span>
        <Button variant="outline" size="xs" aria-label={`Run OCR on ${item.original_filename}`} onClick={() => onRun(item)}>
          {failed ? "Retry OCR" : resume ? "Continue OCR" : here ? "Read with OCR" : "Run OCR"}
        </Button>
        {here && !failed && !resume && <span>It runs on your device, so it is free.</span>}
      </div>
    );
  }

  return (
    <p className="text-xs text-muted-foreground">
      {status === "pending" && `Waiting to run OCR on ${pages}`}
      {status === "running" && `OCR: ${done} of ${pages}`}
      {status === "completed" && `OCR applied to ${pages}`}
    </p>
  );
}
