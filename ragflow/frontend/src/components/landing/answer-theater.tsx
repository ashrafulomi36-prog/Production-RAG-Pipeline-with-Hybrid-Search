"use client";

import { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";
import { FileText } from "lucide-react";

const SCRIPT = [
  {
    question: "What is the RRF constant usually set to?",
    answer: ["The constant k is commonly set to 60", "1", ", which stops the very top ranks from dominating", "1", "."],
    source: { file: "hybrid-retrieval-primer.pdf", page: "Page 3", text: ["…the constant k is commonly set to ", "60", ", which stops the very top ranks from dominating."] },
  },
  {
    question: "ফিশিং চেনার তিনটি উপায় কী কী?",
    answer: ["অপরিচিত প্রেরকের বার্তা, তাড়াহুড়ো করার চাপ এবং সন্দেহজনক লিঙ্ক", "1", "।"],
    source: { file: "digital-safety-bn-ocr.pdf", page: "Page 2", text: ["…ফিশিং চেনার তিনটি উপায় হলো: ", "অপরিচিত প্রেরকের বার্তা, তাড়াহুড়ো করার চাপ এবং সন্দেহজনক লিঙ্ক", "।"] },
  },
  {
    question: "Which GPU does the author recommend?",
    answer: [],
    source: null,
  },
] as const;

const NOT_FOUND = "The documents do not say which GPU to use.";

/** A scripted loop of three questions: a cited answer, a Bengali answer, and an honest "not found". */
export function AnswerTheater() {
  const reduced = useReducedMotion();
  const [scene, setScene] = useState(0);
  const [phase, setPhase] = useState<"typing" | "answer" | "hold">(reduced ? "hold" : "typing");
  const [typed, setTyped] = useState(reduced ? 999 : 0);
  const item = SCRIPT[scene];

  useEffect(() => {
    if (reduced) return;
    if (phase === "typing") {
      if (typed < item.question.length) {
        const timer = setTimeout(() => setTyped((n) => n + 1), 38);
        return () => clearTimeout(timer);
      }
      const timer = setTimeout(() => setPhase("answer"), 450);
      return () => clearTimeout(timer);
    }
    if (phase === "answer") {
      const timer = setTimeout(() => setPhase("hold"), 700);
      return () => clearTimeout(timer);
    }
    const timer = setTimeout(() => {
      setScene((s) => (s + 1) % SCRIPT.length);
      setTyped(0);
      setPhase("typing");
    }, 4200);
    return () => clearTimeout(timer);
  }, [phase, typed, item.question.length, reduced]);

  const shown = phase !== "typing";
  const chip = (n: string, i: number) => (
    <span key={i} className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-accent px-1 text-[11px] font-semibold text-accent-foreground">{n}</span>
  );

  return (
    <div className="grid gap-3 md:grid-cols-5" aria-label="Example of a question and a cited answer">
      <div className="min-h-56 space-y-4 rounded-2xl border bg-card/70 p-5 md:col-span-3">
        <p dir="auto" className="ml-auto flex min-h-10 w-fit max-w-[90%] items-center rounded-2xl rounded-br-md bg-secondary px-3.5 py-2 text-sm">
          {item.question.slice(0, typed)}
          {phase === "typing" && <span className="ml-0.5 inline-block h-4 w-px animate-pulse bg-foreground" aria-hidden />}
        </p>
        {shown && (
          <p dir="auto" className="rise text-sm leading-7">
            {item.answer.length === 0
              ? <span><span className="mr-2 rounded-full bg-warning/15 px-2 py-0.5 text-xs text-warning">Not found in the documents</span>{NOT_FOUND}</span>
              : item.answer.map((part, i) => (/^\d$/.test(part) ? chip(part, i) : <span key={i}>{part}</span>))}
          </p>
        )}
      </div>
      <div className="min-h-56 rounded-2xl border bg-accent/20 p-5 md:col-span-2" style={{ borderColor: shown && item.source ? "color-mix(in oklch, var(--primary) 45%, transparent)" : undefined }}>
        {shown && item.source ? (
          <div className="rise space-y-3">
            <p className="flex items-center gap-2 text-xs">
              <span className="flex size-5 items-center justify-center rounded-md bg-accent font-semibold text-accent-foreground">1</span>
              <FileText className="size-3.5 text-muted-foreground" aria-hidden />
              <span className="truncate font-medium">{item.source.file}</span>
              <span className="ml-auto shrink-0 rounded-full bg-muted px-2 py-0.5 text-muted-foreground">{item.source.page}</span>
            </p>
            <p dir="auto" className="text-xs leading-relaxed text-muted-foreground">
              {item.source.text.map((part, i) => (i === 1 ? <mark key={i} className="rounded bg-primary/25 px-0.5 text-foreground">{part}</mark> : <span key={i}>{part}</span>))}
            </p>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">{shown ? "No passage supports an answer, so none is made up." : "The cited passage appears here."}</p>
        )}
      </div>
    </div>
  );
}
