"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  BookMarked,
  Boxes,
  Cpu,
  FileInput,
  Layers,
  ListOrdered,
  Network,
  ScanText,
  Sparkles,
  Split,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface Stage {
  label: string;
  icon: LucideIcon;
  detail: string;
  tech: string[];
}

export const STAGES: Stage[] = [
  { label: "Upload", icon: FileInput, detail: "Type, size and page limits are checked on the server before anything is read.", tech: ["PDF", "TXT", "Markdown"] },
  { label: "Extract / OCR", icon: ScanText, detail: "Text is pulled page by page. Broken Bengali pages can be re-read with OCR.", tech: ["PyMuPDF", "Tesseract"] },
  { label: "Chunk", icon: Split, detail: "Text is cut into overlapping passages that remember their page number.", tech: ["~1000 chars", "150 overlap"] },
  { label: "Embed", icon: Cpu, detail: "Each passage becomes a vector that captures its meaning, in many languages.", tech: ["multilingual-e5-small", "FastEmbed"] },
  { label: "Vector + BM25", icon: Network, detail: "Meaning search and exact-word search run side by side, with Bengali-aware tokens.", tech: ["Qdrant", "BM25"] },
  { label: "Rank fusion", icon: Layers, detail: "Both ranked lists are merged by rank, so no score scales need matching.", tech: ["Reciprocal Rank Fusion"] },
  { label: "Rerank", icon: ListOrdered, detail: "A cross-encoder re-reads the best candidates against the question.", tech: ["Cross-encoder"] },
  { label: "Context", icon: Boxes, detail: "Neighbouring passages and named pages are added when they help.", tech: ["Adjacent chunks", "Page windows"] },
  { label: "Answer", icon: Sparkles, detail: "The model may use only the passages it is given, or say it cannot answer.", tech: ["Groq", "gpt-oss-120b"] },
  { label: "Citations", icon: BookMarked, detail: "Every cited passage is checked against what was retrieved, then linked to its page.", tech: ["Verified", "Page links"] },
];

export function PipelineViz({ autoplay = true }: { autoplay?: boolean }) {
  const reduced = useReducedMotion();
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const playing = autoplay && !reduced && !paused;

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setActive((i) => (i + 1) % STAGES.length), 2200);
    return () => clearInterval(timer);
  }, [playing]);

  const stage = STAGES[active];
  return (
    <div
      className="space-y-4"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {STAGES.map(({ label, icon: Icon }, i) => (
          <li key={label}>
            <button
              type="button"
              aria-pressed={i === active}
              aria-label={`${i + 1}. ${label}`}
              onClick={() => { setActive(i); setPaused(true); }}
              className={cn(
                "relative flex w-full flex-col items-start gap-2 rounded-xl border p-3 text-left transition-colors",
                i === active ? "border-primary bg-accent/60 shadow-[0_0_0_1px_var(--primary)]" : i < active ? "border-primary/30 bg-card" : "bg-card/40 hover:bg-card",
              )}
            >
              <span className="flex w-full items-center justify-between text-muted-foreground">
                <Icon className={cn("size-4", i <= active && "text-primary")} aria-hidden />
                <span className="font-mono text-[10px] tabular-nums">{String(i + 1).padStart(2, "0")}</span>
              </span>
              <span className="text-xs font-medium">{label}</span>
            </button>
          </li>
        ))}
      </ol>
      <div className="min-h-24 rounded-2xl border bg-card/60 p-4" aria-live="polite">
        <AnimatePresence mode="wait">
          <motion.div
            key={active}
            initial={reduced ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduced ? undefined : { opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="space-y-2"
          >
            <p className="text-sm font-medium">{active + 1}. {stage.label}</p>
            <p className="text-sm text-muted-foreground">{stage.detail}</p>
            <p className="flex flex-wrap gap-1.5">
              {stage.tech.map((t) => (
                <span key={t} className="rounded-full bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground">{t}</span>
              ))}
            </p>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
