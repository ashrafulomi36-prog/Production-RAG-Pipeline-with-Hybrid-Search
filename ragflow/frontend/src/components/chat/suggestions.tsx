import { FileText, Globe2, Hash, Languages, MessageSquareOff, Table2, type LucideIcon } from "lucide-react";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import type { DemoQuestion } from "@/lib/api";

const KIND: Record<DemoQuestion["kind"], { label: string; icon: LucideIcon }> = {
  fact: { label: "Fact", icon: Hash },
  multi: { label: "Across passages", icon: Globe2 },
  page: { label: "Specific page", icon: FileText },
  table: { label: "Table or formula", icon: Table2 },
  bengali: { label: "বাংলা", icon: Languages },
  absent: { label: "Not in the document", icon: MessageSquareOff },
};

export const GENERIC_QUESTIONS: DemoQuestion[] = [
  { text: "Summarize the key points of these documents.", kind: "multi", expect: "" },
  { text: "What does page 1 say?", kind: "page", expect: "" },
  { text: "Which topics do these documents cover?", kind: "multi", expect: "" },
];

export function Suggestions({
  items,
  onPick,
}: {
  items: DemoQuestion[];
  onPick: (text: string) => void;
}) {
  return (
    <ul className="grid w-full gap-2.5 sm:grid-cols-2" aria-label="Example questions">
      {items.slice(0, 6).map((item, i) => {
        const { label, icon: Icon } = KIND[item.kind];
        return (
          <li key={item.text} className="rise" style={{ animationDelay: `${i * 60}ms` }}>
            <SpotlightCard className="h-full bg-card/70">
              <button
                type="button"
                onClick={() => onPick(item.text)}
                className="flex h-full w-full flex-col gap-2 rounded-2xl p-3.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Icon className="size-3.5 text-primary" aria-hidden /> {label}
                </span>
                <span dir="auto" className="text-sm leading-snug">{item.text}</span>
              </button>
            </SpotlightCard>
          </li>
        );
      })}
    </ul>
  );
}
