import type { Metadata } from "next";
import { PageHeader } from "@/components/layout/page-header";
import { SearchPanel } from "@/components/search/search-panel";

export const metadata: Metadata = { title: "Search" };

export default function SearchPage() {
  return (
    <>
      <PageHeader title="Search" />
      <SearchPanel />
    </>
  );
}
