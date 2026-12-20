"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useAuth } from "@/lib/auth";
import {
  createConversation,
  deleteConversation,
  HistoryNotSetUp,
  listConversations,
  pinConversation,
  renameConversation,
  type Conversation,
} from "@/lib/chat-store";
import { makeTitle } from "@/lib/chat-util";

interface ConversationsState {
  items: Conversation[];
  loaded: boolean;
  /** Saving is switched off, with the reason, when the tables are missing or unreachable. */
  problem: string | null;
  setupNeeded: boolean;
  /** Saving works, so chats can be created. */
  canSave: boolean;
  create(firstQuestion: string): Promise<Conversation>;
  rename(id: string, title: string): Promise<void>;
  pin(id: string, pinned: boolean): Promise<void>;
  remove(id: string): Promise<void>;
  /** Move a chat to the top after new activity, without another request. */
  bump(id: string): void;
}

const Context = createContext<ConversationsState | null>(null);

export function ConversationsProvider({ children }: { children: React.ReactNode }) {
  const { session } = useAuth();
  const signedIn = Boolean(session);
  const [items, setItems] = useState<Conversation[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [setupNeeded, setSetupNeeded] = useState(false);

  useEffect(() => {
    if (!signedIn) return;
    let active = true;
    listConversations().then(
      (rows) => {
        if (!active) return;
        setItems(rows);
        setProblem(null);
        setLoaded(true);
      },
      (error: unknown) => {
        if (!active) return;
        setSetupNeeded(error instanceof HistoryNotSetUp);
        setProblem(error instanceof Error ? error.message : "Could not load your chats.");
        setLoaded(true);
      },
    );
    return () => {
      active = false;
    };
  }, [signedIn]);

  const create = useCallback(async (firstQuestion: string) => {
    const created = await createConversation(makeTitle(firstQuestion));
    setItems((current) => [created, ...current]);
    return created;
  }, []);

  const rename = useCallback(async (id: string, title: string) => {
    const clean = makeTitle(title);
    await renameConversation(id, clean);
    setItems((current) => current.map((c) => (c.id === id ? { ...c, title: clean } : c)));
  }, []);

  const pin = useCallback(async (id: string, pinned: boolean) => {
    await pinConversation(id, pinned);
    setItems((current) => current.map((c) => (c.id === id ? { ...c, pinned } : c)));
  }, []);

  const remove = useCallback(async (id: string) => {
    await deleteConversation(id);
    setItems((current) => current.filter((c) => c.id !== id));
  }, []);

  const bump = useCallback((id: string) => {
    const now = new Date().toISOString();
    setItems((current) => current.map((c) => (c.id === id ? { ...c, updated_at: now } : c)));
  }, []);

  const value = useMemo(
    () => ({ items, loaded, problem, setupNeeded, canSave: loaded && !problem, create, rename, pin, remove, bump }),
    [items, loaded, problem, setupNeeded, create, rename, pin, remove, bump],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useConversations(): ConversationsState {
  const value = useContext(Context);
  if (!value) throw new Error("useConversations needs a ConversationsProvider");
  return value;
}

/** The saved-chats state, or null where chats are not saved (the public demo). */
export function useOptionalConversations(): ConversationsState | null {
  return useContext(Context);
}
