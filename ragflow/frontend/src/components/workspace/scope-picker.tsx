"use client";

import { Check, FileText } from "lucide-react";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { cn } from "@/lib/utils";

/** Choose which documents a question or search covers. Empty means all of them. */
export function ScopePicker({
  selected,
  onChange,
}: {
  selected: string[];
  onChange: (ids: string[]) => void;
}) {
  const { ready } = useWorkspace();
  if (ready.length === 0) return null;
  const all = selected.length === 0;
  const toggle = (id: string) =>
    onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);

  return (
    <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Documents to use">
      <button
        type="button"
        aria-pressed={all}
        onClick={() => onChange([])}
        className={cn("rounded-full border px-3 py-1 text-xs transition-colors", all ? "border-primary bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted")}
      >
        All documents
      </button>
      {ready.map((item) => {
        const on = selected.includes(item.id);
        return (
          <button
            key={item.id}
            type="button"
            aria-pressed={on}
            title={item.original_filename}
            onClick={() => toggle(item.id)}
            className={cn("inline-flex max-w-52 items-center gap-1 rounded-full border px-3 py-1 text-xs transition-colors", on ? "border-primary bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-muted")}
          >
            {on ? <Check className="size-3 shrink-0" aria-hidden /> : <FileText className="size-3 shrink-0" aria-hidden />}
            <span className="truncate">{item.original_filename}</span>
          </button>
        );
      })}
    </div>
  );
}
