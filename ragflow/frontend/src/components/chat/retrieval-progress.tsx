"use client";

import { useEffect, useState } from "react";
import { Check, Layers, ListOrdered, Loader2, PenLine, Telescope, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

// The stages a question really goes through, in order. The timing is an estimate: the API
// answers in one piece, so the screen cannot know which stage it is in.
const STEPS: { label: string; icon: LucideIcon; at: number }[] = [
  { label: "Searching by meaning and keywords", icon: Telescope, at: 0 },
  { label: "Merging the two rankings", icon: Layers, at: 1400 },
  { label: "Re-reading the best passages", icon: ListOrdered, at: 2600 },
  { label: "Writing the answer", icon: PenLine, at: 4200 },
];

export function RetrievalProgress() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const timers = STEPS.slice(1).map((s, i) => setTimeout(() => setStep(i + 1), s.at));
    return () => timers.forEach(clearTimeout);
  }, []);

  return (
    <ol className="space-y-1.5" role="status" aria-label="Preparing the answer">
      {STEPS.map(({ label, icon: Icon }, i) => (
        <li key={label} className={cn("flex items-center gap-2.5 text-sm transition-opacity duration-300", i > step ? "opacity-30" : i < step ? "opacity-60" : "opacity-100")}>
          <span className={cn("flex size-5 items-center justify-center rounded-full", i < step ? "bg-success/20 text-success" : "bg-accent text-accent-foreground")}>
            {i < step ? <Check className="size-3" aria-hidden /> : i === step ? <Loader2 className="size-3 animate-spin" aria-hidden /> : <Icon className="size-3" aria-hidden />}
          </span>
          {label}
        </li>
      ))}
    </ol>
  );
}
