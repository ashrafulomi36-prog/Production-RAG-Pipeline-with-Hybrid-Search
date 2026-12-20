import type { ChatResponse } from "@/lib/api";
import { getSupabase } from "@/lib/supabase";

/** Rows of the `conversations` and `chat_turns` tables (see supabase/migrations). */
export interface Conversation {
  id: string;
  title: string;
  pinned: boolean;
  updated_at: string;
}

export interface SavedTurn {
  id: string;
  question: string;
  response: ChatResponse;
  created_at: string;
}

/** Thrown when the tables are missing, so the UI can say how to fix it. */
export class HistoryNotSetUp extends Error {
  constructor() {
    super("Chat history is not set up yet. Run the SQL migration in your Supabase project.");
    this.name = "HistoryNotSetUp";
  }
}

function db() {
  const client = getSupabase();
  if (!client) throw new Error("Sign-in is not configured on this site.");
  return client;
}

function fail(error: { code?: string; message: string } | null): void {
  if (!error) return;
  // 42P01: table does not exist. PGRST205: the API cannot find it in its schema cache.
  if (error.code === "42P01" || error.code === "PGRST205") throw new HistoryNotSetUp();
  throw new Error(error.message);
}

const COLUMNS = "id, title, pinned, updated_at";

export async function listConversations(): Promise<Conversation[]> {
  const { data, error } = await db()
    .from("conversations")
    .select(COLUMNS)
    .order("updated_at", { ascending: false })
    .limit(500);
  fail(error);
  return (data ?? []) as Conversation[];
}

export async function createConversation(title: string): Promise<Conversation> {
  const { data, error } = await db().from("conversations").insert({ title }).select(COLUMNS).single();
  fail(error);
  return data as Conversation;
}

export async function loadTurns(conversationId: string): Promise<SavedTurn[]> {
  const { data, error } = await db()
    .from("chat_turns")
    .select("id, question, response, created_at")
    .eq("conversation_id", conversationId)
    .order("created_at", { ascending: true })
    .limit(500);
  fail(error);
  return (data ?? []) as SavedTurn[];
}

export async function saveTurn(conversationId: string, question: string, response: ChatResponse): Promise<void> {
  const { error } = await db()
    .from("chat_turns")
    .insert({ conversation_id: conversationId, question, response });
  fail(error);
}

export async function renameConversation(id: string, title: string): Promise<void> {
  const { error } = await db().from("conversations").update({ title }).eq("id", id);
  fail(error);
}

export async function pinConversation(id: string, pinned: boolean): Promise<void> {
  const { error } = await db().from("conversations").update({ pinned }).eq("id", id);
  fail(error);
}

export async function deleteConversation(id: string): Promise<void> {
  const { error } = await db().from("conversations").delete().eq("id", id);
  fail(error);
}
