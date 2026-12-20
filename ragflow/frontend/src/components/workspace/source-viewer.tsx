"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { motion, useReducedMotion } from "motion/react";
import { AlertCircle, Loader2, X } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import type { FileType, WorkspaceApi } from "@/lib/api";

const PdfViewer = dynamic(() => import("@/components/pdf/pdf-viewer"), {
  ssr: false,
  loading: () => <Spinner />,
});

export interface SourceRef {
  documentId: string;
  filename: string;
  fileType: FileType;
  /** 1-based page to open; null for text files. */
  page: number | null;
  /** The cited passage, shown beside the page and highlighted in text files. */
  passage: string | null;
}

function Spinner() {
  return (
    <div className="flex flex-1 items-center justify-center" role="status">
      <Loader2 className="size-5 animate-spin text-muted-foreground" aria-label="Loading" />
    </div>
  );
}

function TextFile({ data, passage }: { data: ArrayBuffer; passage: string | null }) {
  const text = new TextDecoder().decode(data);
  const needle = passage?.trim().slice(0, 60) ?? "";
  const at = needle ? text.indexOf(needle) : -1;
  const mark = useRef<HTMLElement>(null);
  useEffect(() => mark.current?.scrollIntoView({ block: "center" }), [at]);
  const end = at >= 0 ? at + (passage?.trim().length ?? 0) : -1;
  return (
    <pre dir="auto" className="min-h-0 flex-1 overflow-auto rounded-lg border bg-card p-3 text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere">
      {at < 0 ? text : (
        <>
          {text.slice(0, at)}
          <mark ref={mark} className="rounded bg-primary/25 text-foreground">{text.slice(at, end)}</mark>
          {text.slice(end)}
        </>
      )}
    </pre>
  );
}

/** The cited passage and the original file, wherever it is shown (side panel or drawer). */
export function SourceBody({ api, source }: { api: WorkspaceApi; source: SourceRef }) {
  const [loaded, setLoaded] = useState<{ id: string; data?: ArrayBuffer; error?: string } | null>(null);
  const [failedFor, setFailedFor] = useState<string | null>(null);
  const id = source.documentId;

  useEffect(() => {
    let cancelled = false;
    api.fetchFile(id).then(
      (data) => !cancelled && setLoaded({ id, data }),
      (error) => !cancelled && setLoaded({ id, error: error instanceof Error ? error.message : "Could not load the file." }),
    );
    return () => {
      cancelled = true;
    };
  }, [api, id]);

  const current = loaded?.id === id ? loaded : null;
  const failed = failedFor === `${id}:${source.page}`;

  return (
    <>
      {source.passage && (
        <blockquote dir="auto" className="max-h-32 shrink-0 overflow-auto rounded-lg border-l-2 border-primary bg-accent/50 px-3 py-2 text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere">
          {source.passage}
        </blockquote>
      )}
      {!current && <Spinner />}
      {current?.error && (
        <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
          <AlertCircle className="size-4" aria-hidden /> {current.error}
        </p>
      )}
      {current?.data && source.fileType === "pdf" && !failed && (
        <PdfViewer data={current.data} initialPage={source.page ?? 1} onFailed={() => setFailedFor(`${id}:${source.page}`)} />
      )}
      {current?.data && source.fileType === "pdf" && failed && (
        <p className="text-sm text-muted-foreground">The page preview could not be drawn in this browser. The cited passage is shown above.</p>
      )}
      {current?.data && source.fileType !== "pdf" && <TextFile data={current.data} passage={source.passage} />}
    </>
  );
}

const subtitle = (source: SourceRef) => (source.page ? `Cited on page ${source.page}` : "Cited passage");

/** Drawer used on screens too narrow for the side panel. */
export function SourceSheet({ api, source, onClose }: { api: WorkspaceApi; source: SourceRef | null; onClose: () => void }) {
  return (
    <Sheet open={!!source} onOpenChange={(open) => !open && onClose()}>
      <SheetContent side="right" className="w-full gap-3 p-4 data-[side=right]:sm:max-w-xl">
        <SheetHeader className="p-0 pr-8">
          <SheetTitle className="truncate" title={source?.filename}>{source?.filename ?? "Source"}</SheetTitle>
          <SheetDescription>{source ? subtitle(source) : ""}</SheetDescription>
        </SheetHeader>
        {source && <SourceBody api={api} source={source} />}
      </SheetContent>
    </Sheet>
  );
}

/** Side panel next to the conversation, so the answer and its evidence stay in view together. */
export function SourceDock() {
  const { api, source, docked, closeSource } = useWorkspace();
  const reduced = useReducedMotion();
  if (!docked || !source) return null;
  return (
    <motion.aside
      aria-label="Source"
      initial={reduced ? false : { opacity: 0, x: 32 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ type: "spring", stiffness: 380, damping: 36 }}
      className="sticky top-0 flex h-dvh w-[26rem] shrink-0 flex-col gap-3 border-l bg-card/50 p-4 backdrop-blur 2xl:w-[32rem]"
    >
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium" title={source.filename}>{source.filename}</p>
          <p className="text-xs text-muted-foreground">{subtitle(source)}</p>
        </div>
        <button type="button" onClick={closeSource} aria-label="Close source" className="rounded-md p-1.5 text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
          <X className="size-4" aria-hidden />
        </button>
      </div>
      <SourceBody api={api} source={source} />
    </motion.aside>
  );
}
