import { CommandPalette } from "@/components/layout/command-palette";
import { Brand } from "@/components/layout/brand";
import { MobileNav } from "@/components/layout/mobile-nav";
import { SidebarContent } from "@/components/layout/sidebar";
import { SourceDock } from "@/components/workspace/source-viewer";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 border-r bg-sidebar p-3 md:block">
        <SidebarContent />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur md:hidden">
          <MobileNav />
          <Brand href="/dashboard" />
        </header>
        <div className="flex min-h-0 flex-1">
          <main className="flex min-w-0 flex-1 flex-col px-4 py-6 md:h-dvh md:overflow-y-auto md:px-8 md:py-8">
            <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6">{children}</div>
          </main>
          <SourceDock />
        </div>
      </div>
      <CommandPalette />
    </div>
  );
}
