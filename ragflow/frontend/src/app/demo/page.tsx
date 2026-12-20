import type { Metadata } from "next";
import { DemoWorkspace } from "@/components/demo/demo-workspace";
import { WorkspaceProvider } from "@/components/workspace/workspace-provider";

export const metadata: Metadata = { title: "Demo" };

export default function DemoPage() {
  return (
    <WorkspaceProvider mode="demo">
      <DemoWorkspace />
    </WorkspaceProvider>
  );
}
