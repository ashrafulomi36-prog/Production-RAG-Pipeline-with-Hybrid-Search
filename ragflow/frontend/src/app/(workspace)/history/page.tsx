import type { Metadata } from "next";
import { HistoryList } from "@/components/history/history-list";
import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = { title: "Chat history" };

export default function HistoryPage() {
  return (
    <>
      <PageHeader title="Chat history" />
      <HistoryList />
    </>
  );
}
