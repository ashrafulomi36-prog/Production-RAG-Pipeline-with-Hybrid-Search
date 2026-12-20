"use client";

import { useState } from "react";
import { Loader2, Search as SearchIcon } from "lucide-react";
import { SearchResults } from "@/components/search/search-results";
import { ScopePicker } from "@/components/workspace/scope-picker";
import { useWorkspace } from "@/components/workspace/workspace-provider";
import { EmptyState } from "@/components/layout/empty-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { SearchResponse } from "@/lib/api";

const TOP_K = 8;

export function SearchPanel() {
  const { api, ready, loaded } = useWorkspace();
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<{ query: string; response: SearchResponse } | null>(null);

  const chosen = scope.filter((id) => ready.some((d) => d.id === id));
  const noDocuments = loaded && ready.length === 0;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const asked = query.trim();
    if (!asked || busy) return;
    setBusy(true);
    setError(null);
    try {
      setOutcome({ query: asked, response: await api.search(asked, TOP_K, chosen) });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Search failed.");
    }
    setBusy(false);
  }

  return (
    <div className="flex flex-col gap-4">
      <form onSubmit={submit} className="flex gap-2">
        <div className="relative flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            dir="auto"
            value={query}
            maxLength={500}
            disabled={noDocuments}
            placeholder="Search by meaning or exact words"
            aria-label="Search query"
            onChange={(event) => setQuery(event.target.value)}
            className="h-10 pl-9"
          />
        </div>
        <Button type="submit" size="lg" className="h-10 px-4" disabled={busy || !query.trim() || noDocuments}>
          {busy && <Loader2 className="animate-spin" aria-hidden />}
          Search
        </Button>
      </form>
      <ScopePicker selected={chosen} onChange={setScope} />
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {outcome ? (
        <SearchResults query={outcome.query} response={outcome.response} />
      ) : (
        !error && (
          <EmptyState
            icon={SearchIcon}
            title={noDocuments ? "Add a document to search" : "Find the passage"}
            description={noDocuments ? "Upload a PDF, text or Markdown file first." : "Each result shows the document and page it came from."}
          />
        )
      )}
    </div>
  );
}
