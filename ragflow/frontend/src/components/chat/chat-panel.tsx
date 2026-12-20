"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowUp, Check, Copy, Loader2 } from "lucide-react";
import { ChatAnswer } from "@/components/chat/chat-answer";
import { RetrievalProgress } from "@/components/chat/retrieval-progress";
import { GENERIC_QUESTIONS, Suggestions } from "@/components/chat/suggestions";
import { useOptionalConversations } from "@/components/history/conversations-provider";
import { LogoMark } from "@/components/layout/brand";
import { ScopePicker } from "@/components/workspace/scope-picker";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { Button } from "@/components/ui/button";
import type { ChatResponse, DemoQuestion } from "@/lib/api";
import { loadTurns, saveTurn } from "@/lib/chat-store";
import { cn } from "@/lib/utils";

interface Turn {
  id: string;
  question: string;
  response?: ChatResponse;
  error?: string;
  /** Just answered on this screen, so the answer is revealed with a short animation. */
  fresh?: boolean;
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      variant="ghost"
      size="xs"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        });
      }}
    >
      {done ? <Check aria-hidden /> : <Copy aria-hidden />}
      {done ? "Copied" : "Copy"}
    </Button>
  );
}

export function ChatPanel({
  suggest,
  conversationId = null,
  tall = false,
}: {
  suggest?: (filenames: string[]) => DemoQuestion[];
  /** The saved chat to show, from the address. Null starts a new chat. */
  conversationId?: string | null;
  /** Fill the height of the screen (the main chat page) instead of a fixed box. */
  tall?: boolean;
}) {
  const { api, ready, loaded } = useWorkspace();
  const history = useOptionalConversations();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [asking, setAsking] = useState(false);
  const [scope, setScope] = useState<string[]>([]);
  const [shownFor, setShownFor] = useState<string | null>(conversationId);
  const [loadingHistory, setLoadingHistory] = useState(conversationId !== null);
  const [problem, setProblem] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const current = useRef<string | null>(conversationId);
  const skipLoad = useRef<string | null>(null);

  // Another chat was picked: clear the screen now, load it in the effect below.
  if (shownFor !== conversationId) {
    setShownFor(conversationId);
    setTurns([]);
    setProblem(null);
    setLoadingHistory(conversationId !== null);
  }

  useEffect(() => {
    current.current = shownFor;
  }, [shownFor]);

  const canSave = Boolean(history?.canSave);
  useEffect(() => {
    if (!conversationId) return;
    if (skipLoad.current === conversationId) {
      skipLoad.current = null; // a chat created by this very screen: its turns are already here
      return;
    }
    if (!history?.loaded) return;
    let active = true;
    loadTurns(conversationId).then(
      (saved) => {
        if (!active) return;
        setTurns(saved.map((t) => ({ id: t.id, question: t.question, response: t.response })));
        setLoadingHistory(false);
      },
      (error: unknown) => {
        if (!active) return;
        setProblem(error instanceof Error ? error.message : "Could not load this chat.");
        setLoadingHistory(false);
      },
    );
    return () => {
      active = false;
    };
  }, [conversationId, history?.loaded]);

  useEffect(() => {
    const quiet = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    end.current?.scrollIntoView({ behavior: quiet ? "auto" : "smooth", block: "end" });
  }, [turns]);

  // The box grows with the text, up to a limit.
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, 176)}px`;
  }, [question]);

  // "/" jumps to the box, like many chat apps.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing = target?.matches("input, textarea, [contenteditable]");
      if (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey) {
        event.preventDefault();
        box.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const chosen = scope.filter((id) => ready.some((d) => d.id === id));

  async function save(asked: string, response: ChatResponse) {
    if (!history || !canSave) return;
    try {
      let id = current.current;
      if (!id) {
        const created = await history.create(asked);
        id = created.id;
        current.current = id;
        skipLoad.current = id;
        setShownFor(id);
        // Update the address without reloading, so a refresh or a shared link reopens this chat.
        window.history.replaceState(null, "", `/chat?c=${id}`);
      }
      await saveTurn(id, asked, response);
      history.bump(id);
    } catch (error) {
      setProblem(error instanceof Error ? `This answer was not saved: ${error.message}` : "This answer was not saved.");
    }
  }

  async function ask(text: string) {
    const asked = text.trim();
    if (!asked || asking) return;
    const id = crypto.randomUUID();
    setAsking(true);
    setQuestion("");
    setProblem(null);
    setTurns((previous) => [...previous, { id, question: asked }]);
    try {
      const response = await api.ask(asked, chosen);
      setTurns((previous) => previous.map((t) => (t.id === id ? { ...t, response, fresh: true } : t)));
      await save(asked, response);
    } catch (caught) {
      const error = caught instanceof Error ? caught.message : "Chat failed.";
      setTurns((previous) => previous.map((t) => (t.id === id ? { ...t, error } : t)));
      setQuestion((typed) => typed || asked); // ready to send again
    }
    setAsking(false);
  }

  const noDocuments = loaded && ready.length === 0;
  const names = chosen.flatMap((id) => ready.find((d) => d.id === id)?.original_filename ?? []);
  const custom = suggest?.(names) ?? [];
  const items = custom.length ? custom : GENERIC_QUESTIONS;
  const empty = turns.length === 0 && !loadingHistory;

  return (
    <div className={cn("flex min-h-0 flex-col", tall ? "h-[calc(100dvh-6.5rem)] md:h-[calc(100dvh-4rem)]" : "h-[72dvh] min-h-[30rem]")}>
      <div className="relative min-h-0 flex-1 overflow-y-auto" aria-live="polite">
        {empty && <div className="aurora" aria-hidden />}
        <div className="relative mx-auto flex min-h-full w-full max-w-3xl flex-col gap-8 px-1 py-6">
          {loadingHistory && (
            <p className="m-auto flex items-center gap-2 text-sm text-muted-foreground" role="status">
              <Loader2 className="size-4 animate-spin" aria-hidden /> Opening chat…
            </p>
          )}
          {empty && (
            <div className="m-auto flex w-full flex-col items-center gap-8 py-8 text-center">
              <div className="flex flex-col items-center gap-4">
                <LogoMark className="size-14 shadow-lg" />
                <h1 className="text-gradient text-3xl font-semibold tracking-tight md:text-4xl">
                  {noDocuments ? "Add a document to begin" : "What would you like to know?"}
                </h1>
                <p className="max-w-md text-sm text-muted-foreground">
                  {noDocuments ? "Upload a PDF, text or Markdown file, then ask about it here." : "Answers come only from your documents, with the page to check."}
                </p>
              </div>
              {!noDocuments && <Suggestions items={items} onPick={(text) => void ask(text)} />}
            </div>
          )}
          {turns.map((turn) => (
            <div key={turn.id} className="flex flex-col gap-5">
              <p dir="auto" className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-[15px] leading-7 whitespace-pre-wrap wrap-anywhere">
                {turn.question}
              </p>
              <div className="flex gap-3">
                <LogoMark className="mt-0.5 size-7 shrink-0" />
                <div className="min-w-0 flex-1">
                  {turn.response ? (
                    <>
                      <ChatAnswer response={turn.response} animate={Boolean(turn.fresh)} />
                      <div className="mt-1 -ml-2"><CopyButton text={turn.response.answer} /></div>
                    </>
                  ) : turn.error ? (
                    <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
                      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {turn.error}
                    </p>
                  ) : (
                    <RetrievalProgress />
                  )}
                </div>
              </div>
            </div>
          ))}
          <div ref={end} />
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl space-y-2 pt-2">
        {problem && <p role="alert" className="flex items-center gap-2 text-xs text-warning"><AlertTriangle className="size-3.5 shrink-0" aria-hidden /> {problem}</p>}
        <ScopePicker selected={chosen} onChange={setScope} />
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void ask(question);
          }}
          className="flex items-end gap-2 rounded-3xl border bg-card p-2 shadow-lg transition focus-within:border-primary/60 focus-within:ring-4 focus-within:ring-ring/20"
        >
          <textarea
            ref={box}
            dir="auto"
            rows={1}
            value={question}
            maxLength={2000}
            disabled={noDocuments}
            placeholder="Ask about your documents…  ( / to focus )"
            aria-label="Question"
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                void ask(question);
              }
            }}
            className="max-h-44 min-h-10 flex-1 resize-none bg-transparent px-3 py-2 text-[15px] outline-none placeholder:text-muted-foreground"
          />
          <Button type="submit" size="icon-lg" className="rounded-full" disabled={asking || !question.trim() || noDocuments} aria-label="Send">
            {asking ? <Loader2 className="animate-spin" aria-hidden /> : <ArrowUp aria-hidden />}
          </Button>
        </form>
        <p className="pb-1 text-center text-[11px] text-muted-foreground">Enter to send · Shift+Enter for a new line · check the cited page before relying on an answer</p>
      </div>
    </div>
  );
}
