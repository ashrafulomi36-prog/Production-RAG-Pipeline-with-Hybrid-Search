"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { Session } from "@supabase/supabase-js";
import { SIGNED_OUT_EVENT } from "@/lib/api";
import { AUTH_CONFIGURED } from "@/lib/config";
import { getSupabase } from "@/lib/supabase";

interface AuthState {
  /** False when the Supabase environment variables are missing. */
  configured: boolean;
  /** True until the stored session has been read. */
  loading: boolean;
  session: Session | null;
  signIn(email: string, password: string): Promise<string | null>;
  /** Returns an error message, or null. `confirm` means check your email. */
  signUp(email: string, password: string): Promise<{ error: string | null; confirm: boolean }>;
  signOut(): Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(AUTH_CONFIGURED);

  useEffect(() => {
    const supabase = getSupabase();
    if (!supabase) return;
    let active = true;
    void supabase.auth.getSession().then(({ data }) => {
      if (!active) return;
      setSession(data.session);
      setLoading(false);
    });
    const { data } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      setLoading(false);
    });
    // The server rejected our token: leave the session instead of failing quietly.
    const expired = () => void supabase.auth.signOut();
    window.addEventListener(SIGNED_OUT_EVENT, expired);
    return () => {
      active = false;
      data.subscription.unsubscribe();
      window.removeEventListener(SIGNED_OUT_EVENT, expired);
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const supabase = getSupabase();
    if (!supabase) return "Sign-in is not configured on this site.";
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    return error ? error.message : null;
  }, []);

  const signUp = useCallback(async (email: string, password: string) => {
    const supabase = getSupabase();
    if (!supabase) return { error: "Sign-up is not configured on this site.", confirm: false };
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: { emailRedirectTo: `${window.location.origin}/login` },
    });
    return { error: error ? error.message : null, confirm: !error && !data.session };
  }, []);

  const signOut = useCallback(async () => {
    await getSupabase()?.auth.signOut();
  }, []);

  const value = useMemo(
    () => ({ configured: AUTH_CONFIGURED, loading, session, signIn, signUp, signOut }),
    [loading, session, signIn, signUp, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth needs an AuthProvider");
  return value;
}
