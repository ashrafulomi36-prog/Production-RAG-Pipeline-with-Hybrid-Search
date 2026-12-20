"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import { useReducedMotion } from "motion/react";
import { Info, ScanText } from "lucide-react";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import type { ChatResponse, Citation } from "@/lib/api";
import { fileTypeOf, pageLabel } from "@/lib/format";

const MARKER = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
const CHARS_PER_SECOND = 700;

/** Reveals new answers quickly, letter by letter (by whole characters, so Bengali stays intact). */
function useReveal(text: string, enabled: boolean) {
  const letters = useMemo(() => [...new Intl.Segmenter().segment(text)].map((s) => s.segment), [text]);
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const next = Math.min(letters.length, Math.floor(((now - start) / 1000) * CHARS_PER_SECOND));
      setCount(next);
      if (next < letters.length) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [letters, enabled]);
  const shown = enabled ? count : letters.length;
  return { text: letters.slice(0, shown).join(""), done: shown >= letters.length };
}

/** A numbered chip. Hover or focus shows the passage; click opens the page. */
function Chip({ citation, onOpen }: { citation: Citation; onOpen: () => void }) {
  return (
    <span className="group/cite relative mx-0.5 inline-block align-baseline">
      <button
        type="button"
        onClick={onOpen}
        aria-label={`Open source ${citation.number}: ${citation.filename}, ${pageLabel(citation.page_start, citation.page_end, citation.chunk_index)}`}
        className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-accent px-1 text-[11px] font-semibold text-accent-foreground outline-none transition-colors hover:bg-primary hover:text-primary-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        {citation.number}
      </button>
      <span
        role="tooltip"
        className="pointer-events-none invisible absolute bottom-full left-1/2 z-30 mb-2 block w-72 max-w-[80vw] -translate-x-1/2 rounded-xl border bg-popover p-3 text-left text-xs font-normal whitespace-normal text-popover-foreground opacity-0 shadow-xl transition duration-150 group-focus-within/cite:visible group-focus-within/cite:opacity-100 group-hover/cite:visible group-hover/cite:opacity-100"
      >
        <span className="mb-1 flex items-center gap-1.5 font-medium">
          <span className="truncate">{citation.filename}</span>
          <span className="shrink-0 rounded-full bg-muted px-1.5 py-0.5 font-normal text-muted-foreground">
            {pageLabel(citation.page_start, citation.page_end, citation.chunk_index)}
          </span>
        </span>
        <span dir="auto" className="line-clamp-4 block leading-relaxed text-muted-foreground">{citation.text}</span>
      </span>
    </span>
  );
}

function withMarkers(text: string, citations: Map<number, Citation>, open: (c: Citation) => void) {
  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(MARKER)) {
    const at = match.index ?? 0;
    parts.push(text.slice(last, at));
    parts.push(
      <span key={at} className="whitespace-nowrap">
        {match[1].split(",").map((raw) => {
          const n = Number(raw.trim());
          const citation = citations.get(n);
          return citation ? <Chip key={n} citation={citation} onOpen={() => open(citation)} /> : <Fragment key={n}>[{n}]</Fragment>;
        })}
      </span>,
    );
    last = at + match[0].length;
  }
  parts.push(text.slice(last));
  return parts;
}

export function ChatAnswer({ response, animate }: { response: ChatResponse; animate: boolean }) {
  const { documents, openSource } = useWorkspace();
  const reduced = useReducedMotion();
  const { text, done } = useReveal(response.answer, animate && !reduced);
  const byNumber = useMemo(() => new Map(response.citations.map((c) => [c.number, c])), [response.citations]);
  const waiting = response.unindexed_documents;

  function open(citation: Citation) {
    openSource({
      documentId: citation.document_id,
      filename: citation.filename,
      fileType: fileTypeOf(citation.filename),
      page: citation.page_start,
      passage: citation.text,
    });
  }

  return (
    <div className="flex flex-col gap-3">
      {!response.answered && (
        <p className="inline-flex w-fit items-center gap-1.5 rounded-full bg-warning/15 px-2.5 py-1 text-xs font-medium text-warning">
          <Info className="size-3.5" aria-hidden /> Not found in the documents
        </p>
      )}
      {/* Plain text: the answer comes from a model reading untrusted documents. */}
      <p dir="auto" className="text-[15px] leading-7 whitespace-pre-wrap wrap-anywhere">
        {withMarkers(text, byNumber, open)}
      </p>
      {done && (
        <div className="flex flex-col gap-3 rise">
          {response.pages.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Read from PDF {response.pages.length === 1 ? "page" : "pages"} {response.pages.join(", ")}.
            </p>
          )}
          {response.notice && <p dir="auto" role="note" className="text-xs text-muted-foreground">{response.notice}</p>}
          {response.citations.length > 0 && (
            <ul className="grid gap-2 sm:grid-cols-2" aria-label="Sources">
              {response.citations.map((citation) => {
                const ocr = documents.find((d) => d.id === citation.document_id)?.ocr?.status === "completed";
                return (
                  <li key={citation.number}>
                    <SpotlightCard className="h-full bg-card/60">
                      <button
                        type="button"
                        onClick={() => open(citation)}
                        className="flex h-full w-full flex-col gap-1.5 rounded-2xl p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <span className="flex items-center gap-2 text-xs">
                          <span className="flex size-5 shrink-0 items-center justify-center rounded-md bg-accent font-semibold text-accent-foreground">{citation.number}</span>
                          <span className="truncate font-medium" title={citation.filename}>{citation.filename}</span>
                          <span className="ml-auto shrink-0 rounded-full bg-muted px-2 py-0.5 text-muted-foreground">
                            {pageLabel(citation.page_start, citation.page_end, citation.chunk_index)}
                          </span>
                        </span>
                        <span dir="auto" className="line-clamp-3 text-xs leading-relaxed text-muted-foreground wrap-anywhere">{citation.text}</span>
                        {ocr && (
                          <span className="inline-flex items-center gap-1 text-[11px] text-warning" title="This text was read by OCR and may contain mistakes.">
                            <ScanText className="size-3" aria-hidden /> Read by OCR, may contain errors
                          </span>
                        )}
                      </button>
                    </SpotlightCard>
                  </li>
                );
              })}
            </ul>
          )}
          {waiting > 0 && (
            <p className="text-xs text-muted-foreground">
              {waiting === 1 ? "1 document is" : `${waiting} documents are`} not searchable yet, so {waiting === 1 ? "it was" : "they were"} not read.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
