"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { Button } from "@/components/ui/button";

/** One PDF page at a time, drawn on a canvas, with previous/next. Loaded on demand. */
export default function PdfViewer({
  data,
  initialPage,
  onFailed,
}: {
  data: ArrayBuffer;
  initialPage: number;
  onFailed: () => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(initialPage);
  const [askedPage, setAskedPage] = useState(initialPage);
  // A new citation on the same document jumps to its page without reloading the file.
  if (askedPage !== initialPage) {
    setAskedPage(initialPage);
    setPage(pdf ? Math.min(Math.max(1, initialPage), pdf.numPages) : initialPage);
  }
  const [width, setWidth] = useState(0);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    let cancelled = false;
    let task: { destroy(): Promise<void> } | null = null;
    (async () => {
      const pdfjs = await import("pdfjs-dist");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        "pdfjs-dist/build/pdf.worker.min.mjs",
        import.meta.url,
      ).toString();
      const loading = pdfjs.getDocument({ data: new Uint8Array(data.slice(0)) });
      task = loading;
      const loaded = await loading.promise;
      if (cancelled) return;
      setPdf(loaded);
      setPage(Math.min(Math.max(1, initialPage), loaded.numPages));
    })().catch(() => !cancelled && onFailed());
    return () => {
      cancelled = true;
      void task?.destroy();
    };
  }, [data, onFailed]); // eslint-disable-line react-hooks/exhaustive-deps -- the first page is set once, below

  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!pdf || !width || !canvas.current) return;
    let cancelled = false;
    let task: { cancel(): void; promise: Promise<unknown> } | null = null;
    (async () => {
      setBusy(true);
      const current = await pdf.getPage(page);
      const base = current.getViewport({ scale: 1 });
      const ratio = window.devicePixelRatio || 1;
      const viewport = current.getViewport({ scale: (width / base.width) * ratio });
      const element = canvas.current;
      if (!element || cancelled) return;
      element.width = Math.floor(viewport.width);
      element.height = Math.floor(viewport.height);
      element.style.width = `${Math.floor(viewport.width / ratio)}px`;
      element.style.height = `${Math.floor(viewport.height / ratio)}px`;
      task = current.render({ canvas: element, viewport });
      await task.promise;
      if (!cancelled) setBusy(false);
    })().catch((error) => {
      // A render that was cancelled by moving to another page is not a failure.
      if (!cancelled && error?.name !== "RenderingCancelledException") onFailed();
    });
    return () => {
      cancelled = true;
      task?.cancel();
    };
  }, [pdf, page, width, onFailed]);

  const pages = pdf?.numPages ?? 0;
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <Button variant="outline" size="icon-sm" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
          <ChevronLeft aria-hidden />
        </Button>
        <span className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
          Page {page}{pages ? ` of ${pages}` : ""}
        </span>
        <Button variant="outline" size="icon-sm" aria-label="Next page" disabled={!pages || page >= pages} onClick={() => setPage((p) => p + 1)}>
          <ChevronRight aria-hidden />
        </Button>
      </div>
      <div ref={box} className="relative min-h-0 flex-1 overflow-auto rounded-lg border bg-white">
        <canvas ref={canvas} aria-label={`PDF page ${page}`} />
        {busy && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/60">
            <Loader2 className="size-5 animate-spin text-neutral-500" aria-hidden />
          </div>
        )}
      </div>
    </div>
  );
}
