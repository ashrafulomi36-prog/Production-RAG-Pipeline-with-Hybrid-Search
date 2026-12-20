"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, MailCheck } from "lucide-react";
import { LogoMark } from "@/components/layout/brand";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/lib/auth";

const MIN_PASSWORD = 8;

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { configured, loading, session, signIn, signUp } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const register = mode === "register";

  useEffect(() => {
    if (session) router.replace("/dashboard");
  }, [session, router]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (register && password.length < MIN_PASSWORD) {
      setError(`Use at least ${MIN_PASSWORD} characters.`);
      return;
    }
    setBusy(true);
    setError(null);
    if (register) {
      const result = await signUp(email.trim(), password);
      setError(result.error);
      setConfirm(result.confirm);
    } else {
      setError(await signIn(email.trim(), password));
    }
    setBusy(false);
  }

  return (
    <div className="relative flex min-h-dvh items-center justify-center overflow-hidden px-4">
      <div className="bg-grid pointer-events-none absolute inset-0" aria-hidden />
      <div className="glow pointer-events-none absolute top-[-10rem] left-1/2 size-[36rem] -translate-x-1/2 opacity-60" aria-hidden />
      <div className="relative w-full max-w-sm space-y-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <Link href="/" aria-label="RAGFlow home"><LogoMark className="size-11" /></Link>
          <h1 className="text-xl font-semibold tracking-tight">
            {register ? "Create your workspace" : "Welcome back"}
          </h1>
        </div>

        {confirm ? (
          <div className="flex flex-col items-center gap-3 rounded-2xl border bg-card/80 p-6 text-center backdrop-blur" role="status">
            <MailCheck className="size-8 text-success" aria-hidden />
            <p className="text-sm">Check your email to confirm the account, then sign in.</p>
            <Link href="/login" className={buttonVariants({ variant: "outline" })}>Go to sign in</Link>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4 rounded-2xl border bg-card/80 p-6 shadow-lg backdrop-blur">
            {!configured && !loading && (
              <p role="alert" className="rounded-lg bg-warning/15 px-3 py-2 text-xs text-warning">
                Sign-in is not configured on this site yet.
              </p>
            )}
            <label className="block space-y-1.5 text-sm">
              <span className="text-muted-foreground">Email</span>
              <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="block space-y-1.5 text-sm">
              <span className="text-muted-foreground">Password</span>
              <Input
                type="password"
                autoComplete={register ? "new-password" : "current-password"}
                required
                minLength={register ? MIN_PASSWORD : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <Button type="submit" size="lg" className="w-full" disabled={busy || !configured}>
              {busy && <Loader2 className="animate-spin" aria-hidden />}
              {register ? "Create account" : "Sign in"}
            </Button>
          </form>
        )}

        <p className="text-center text-sm text-muted-foreground">
          {register ? "Already have an account?" : "New here?"}{" "}
          <Link href={register ? "/login" : "/register"} className="text-primary underline-offset-4 hover:underline">
            {register ? "Sign in" : "Create an account"}
          </Link>
          <span aria-hidden> · </span>
          <Link href="/demo" className="text-primary underline-offset-4 hover:underline">Try the demo</Link>
        </p>
      </div>
    </div>
  );
}
