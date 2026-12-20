import { Button } from "@/components/ui/button";
import type { DocumentItem } from "@/lib/api";

/** Search indexing state, shown under a document whose text was extracted. */
export function IndexProgress({
  item,
  onRetry,
}: {
  item: DocumentItem;
  onRetry: (item: DocumentItem) => void;
}) {
  const index = item.index;
  if (!index) return null;
  const { status, indexed_chunks: done, total_chunks: total, error_message } = index;

  if (status === "failed") {
    return (
      <div className="flex flex-wrap items-center gap-2 text-xs text-destructive">
        <span>{error_message ?? "Indexing failed."}</span>
        <Button
          variant="outline"
          size="xs"
          aria-label={`Retry indexing ${item.original_filename}`}
          onClick={() => onRetry(item)}
        >
          Retry
        </Button>
      </div>
    );
  }

  if (status === "indexing") {
    const percent = total ? Math.round((done / total) * 100) : 0;
    return (
      <div className="space-y-1 text-xs text-muted-foreground">
        <p>{total ? `Indexing: ${done} of ${total} chunks` : "Indexing…"}</p>
        <div
          role="progressbar"
          aria-label={`Indexing progress for ${item.original_filename}`}
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-1.5 max-w-xs overflow-hidden rounded-full bg-muted"
        >
          <div className="h-full bg-primary" style={{ width: `${percent}%` }} />
        </div>
      </div>
    );
  }

  return (
    <div className="text-xs text-muted-foreground">
      <p>{status === "completed" ? "Searchable" : "Waiting to be indexed"}</p>
      {status === "pending" && error_message && <p>{error_message}</p>}
    </div>
  );
}
