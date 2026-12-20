"use client";

import { useEffect, useState } from "react";
import { getHealth, getIndexStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

type Light = "checking" | "ok" | "bad";

function Chip({ label, state, hint }: { label: string; state: Light; hint?: string }) {
  const dot = { checking: "bg-muted-foreground/50 animate-pulse", ok: "bg-success", bad: "bg-destructive" }[state];
  return (
    <span title={hint} className="inline-flex items-center gap-1.5 rounded-full border bg-card/60 px-2.5 py-1 text-xs">
      <span className={cn("size-2 rounded-full", dot)} aria-hidden />
      {label}
      <span className="sr-only">: {state === "ok" ? "working" : state === "bad" ? "problem" : "checking"}</span>
    </span>
  );
}

/** Whether the API is reachable and the embedding model is installed. */
export function BackendStatus() {
  const [api, setApi] = useState<Light>("checking");
  const [model, setModel] = useState<Light>("checking");
  const [problem, setProblem] = useState<string | undefined>();

  useEffect(() => {
    let active = true;
    getHealth().then(
      () => active && setApi("ok"),
      () => active && setApi("bad"),
    );
    getIndexStatus().then(
      (status) => {
        if (!active) return;
        setModel(status.model_available ? "ok" : "bad");
        setProblem(status.problem ?? undefined);
      },
      () => active && setModel("bad"),
    );
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="flex flex-wrap gap-2" aria-label="System status">
      <Chip label="API" state={api} />
      <Chip label="Embeddings" state={model} hint={problem} />
    </div>
  );
}
