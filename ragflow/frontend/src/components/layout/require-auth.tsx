"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";

/** Keeps signed-out visitors out of the workspace screens. The backend enforces it too. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { configured, loading, session } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (configured && !loading && !session) router.replace("/login");
  }, [configured, loading, session, router]);

  if (!configured) {
    return (
      <div className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-3 px-4 text-center">
        <ShieldAlert className="size-8 text-warning" aria-hidden />
        <h1 className="text-lg font-semibold">Sign-in is not set up</h1>
        <p className="text-sm text-muted-foreground">
          Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY, then restart.
        </p>
        <Link href="/demo" className={buttonVariants({ variant: "outline" })}>
          Open the demo instead
        </Link>
      </div>
    );
  }
  if (loading || !session) {
    return (
      <div className="flex min-h-dvh items-center justify-center gap-2 text-sm text-muted-foreground" role="status">
        <Loader2 className="size-4 animate-spin" aria-hidden /> Loading…
      </div>
    );
  }
  return <>{children}</>;
}
