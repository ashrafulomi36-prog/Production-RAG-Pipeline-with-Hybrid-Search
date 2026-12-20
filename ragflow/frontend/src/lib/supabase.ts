import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { AUTH_CONFIGURED, SUPABASE_ANON_KEY, SUPABASE_URL } from "@/lib/config";

let client: SupabaseClient | null | undefined;

/** The browser auth client, or null when Supabase is not configured. */
export function getSupabase(): SupabaseClient | null {
  if (client === undefined) {
    client = AUTH_CONFIGURED
      ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
          auth: { persistSession: true, autoRefreshToken: true },
        })
      : null;
  }
  return client;
}

/** The current access token, refreshed by the client when it is about to expire. */
export async function accessToken(): Promise<string | null> {
  const supabase = getSupabase();
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}
