import type { Metadata } from "next";
import { PageHeader } from "@/components/layout/page-header";
import { PipelineViz } from "@/components/landing/pipeline";
import { RetrievalViz } from "@/components/landing/retrieval-viz";

export const metadata: Metadata = { title: "Pipeline" };

export default function PipelinePage() {
  return (
    <>
      <PageHeader title="Pipeline" />
      <PipelineViz autoplay={false} />
      <h2 className="mt-4 text-sm font-medium text-muted-foreground">Merging two rankings</h2>
      <RetrievalViz />
    </>
  );
}
