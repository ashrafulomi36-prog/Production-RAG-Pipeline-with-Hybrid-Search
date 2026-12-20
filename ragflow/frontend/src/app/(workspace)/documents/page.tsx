import type { Metadata } from "next";
import { DocumentManager } from "@/components/documents/document-manager";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Documents" };

export default function DocumentsPage() {
  return (
    <>
      <PageHeader title="Documents" />
      <DocumentManager />
    </>
  );
}
