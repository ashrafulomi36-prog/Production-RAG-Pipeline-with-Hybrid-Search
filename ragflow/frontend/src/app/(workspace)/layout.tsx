import { AppShell } from "@/components/layout/app-shell";
import { ConversationsProvider } from "@/components/history/conversations-provider";
import { RequireAuth } from "@/components/layout/require-auth";
import { WorkspaceProvider } from "@/components/workspace/workspace-provider";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <WorkspaceProvider mode="user">
        <ConversationsProvider>
          <AppShell>{children}</AppShell>
        </ConversationsProvider>
      </WorkspaceProvider>
    </RequireAuth>
  );
}
