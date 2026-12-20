"use client";

import { useState } from "react";
import { ChevronDown, ExternalLink, FileText, Info } from "lucide-react";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { Button } from "@/components/ui/button";
import type { SearchResponse, SearchResult } from "@/lib/api";
import { fileTypeOf, pageLabel } from "@/lib/format";
import { cn } from "@/lib/utils";

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The start of the passage, with the query's words marked. */
function Snippet({ text, query }: { text: string; query: string }) {
  const words = query.split(/\s+/).filter((w) => w.length > 1).map(escape);
  const clipped = text.length > 380 ? `${text.slice(0, 380)}…` : text;
  if (words.length === 0) return <>{clipped}</>;
  const pattern = new RegExp(`(${words.join("|")})`, "giu");
  return (
    <>
      {clipped.split(pattern).map((part, i) =>
        i % 2 === 1 ? <mark key={i} className="rounded bg-primary/25 px-0.5 text-foreground">{part}</mark> : part,
      )}
    </>
  );
}

function Method({ on, label, hint }: { on: boolean; label: string; hint: string }) {
  if (!on) return null;
  return <span title={hint} className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">{label}</span>;
}

const num = (value: number | null, digits = 3) => (value === null ? "–" : value.toFixed(digits));

function Result({ item, query, reranked }: { item: SearchResult; query: string; reranked: boolean }) {
  const { openSource } = useWorkspace();
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-2xl border bg-card p-4">
      <div className="flex items-center gap-2 text-xs">
        <span className="flex size-6 shrink-0 items-center justify-center rounded-md bg-accent font-semibold text-accent-foreground">{item.rank}</span>
        <FileText className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
        <span className="truncate font-medium" title={item.filename}>{item.filename}</span>
        <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-muted-foreground">{pageLabel(item.page_start, item.page_end, item.chunk_index)}</span>
        <span className="ml-auto flex shrink-0 gap-1">
          <Method on={item.similarity !== null} label="Meaning" hint="Found by comparing meaning (embeddings)" />
          <Method on={item.keyword_score !== null} label="Keywords" hint="Found by matching words (BM25)" />
          <Method on={reranked && item.rerank_score !== null} label="Reranked" hint="Re-scored by the cross-encoder" />
        </span>
      </div>
      <p dir="auto" className="mt-3 text-sm leading-relaxed whitespace-pre-wrap wrap-anywhere">
        <Snippet text={item.text} query={query} />
      </p>
      <div className="mt-3 flex items-center justify-between">
        <Button
          variant="ghost"
          size="xs"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          Technical details
          <ChevronDown className={cn("transition-transform", open && "rotate-180")} aria-hidden />
        </Button>
        <Button
          variant="outline"
          size="xs"
          onClick={() => openSource({ documentId: item.document_id, filename: item.filename, fileType: fileTypeOf(item.filename), page: item.page_start, passage: item.text })}
        >
          <ExternalLink aria-hidden /> Open source
        </Button>
      </div>
      {open && (
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 rounded-lg bg-muted/50 p-3 text-xs sm:grid-cols-4">
          {[
            ["Fused score", num(item.score, 4)],
            ["Similarity", num(item.similarity)],
            ["BM25", num(item.keyword_score, 2)],
            ["Rerank", num(item.rerank_score, 2)],
          ].map(([label, value]) => (
            <div key={label}>
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="font-mono tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  );
}

export function SearchResults({ query, response }: { query: string; response: SearchResponse }) {
  const waiting = response.unindexed_documents;
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-muted-foreground" role="status">
        {response.results.length === 0
          ? "No matching passages."
          : `${response.results.length} passages for “${query}”`}
        {response.results.length > 0 && !response.reranked && " · hybrid order (reranker not used)"}
      </p>
      {waiting > 0 && (
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Info className="size-3.5" aria-hidden />
          {waiting === 1 ? "1 document is" : `${waiting} documents are`} not searchable yet.
        </p>
      )}
      <ul className="flex flex-col gap-3">
        {response.results.map((item) => (
          <Result key={`${item.document_id}-${item.chunk_index}`} item={item} query={query} reranked={response.reranked} />
        ))}
      </ul>
    </div>
  );
}
