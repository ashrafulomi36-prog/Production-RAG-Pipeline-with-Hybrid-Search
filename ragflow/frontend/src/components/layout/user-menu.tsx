"use client";

import { LogOut } from "lucide-react";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";

export function UserMenu() {
  const { session, signOut } = useAuth();
  const email = session?.user.email ?? "";
  return (
    <div className="flex items-center gap-2 rounded-xl border bg-card/60 p-2">
      <span
        aria-hidden
        className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-semibold text-accent-foreground uppercase"
      >
        {email.slice(0, 1) || "?"}
      </span>
      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground" title={email}>
        {email}
      </span>
      <ThemeToggle />
      <Button variant="ghost" size="icon" aria-label="Sign out" onClick={() => void signOut()}>
        <LogOut aria-hidden />
      </Button>
    </div>
  );
}
