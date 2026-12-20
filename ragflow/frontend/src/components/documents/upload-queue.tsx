import { CircleAlert, CircleCheck, LoaderCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export interface UploadItem {
  key: string;
  name: string;
  state: "waiting" | "uploading" | "done" | "error";
  progress: number;
  message?: string;
}

function describe({ state, progress, message }: UploadItem): string {
  if (state === "waiting") return "Waiting…";
  if (state === "uploading") {
    return progress < 1
      ? `Uploading ${Math.round(progress * 100)}%`
      : "Processing…";
  }
  return message ?? "";
}

export function UploadQueue({
  items,
  onClear,
}: {
  items: UploadItem[];
  onClear: () => void;
}) {
  const busy = items.some(
    (item) => item.state === "waiting" || item.state === "uploading",
  );

  return (
    <Card className="gap-3 px-4">
      <div className="flex items-center justify-between">
        <h2 className="font-medium">Uploads</h2>
        {!busy && (
          <Button variant="ghost" size="sm" onClick={onClear}>
            <X aria-hidden />
            Clear
          </Button>
        )}
      </div>
      <ul className="flex flex-col gap-3" aria-live="polite">
        {items.map((item) => (
          <li key={item.key} className="flex items-start gap-2 text-sm">
            {item.state === "done" ? (
              <CircleCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
            ) : item.state === "error" ? (
              <CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
            ) : (
              <LoaderCircle className="mt-0.5 size-4 shrink-0 animate-spin text-muted-foreground" aria-hidden />
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{item.name}</p>
              <p className={item.state === "error" ? "text-destructive" : "text-muted-foreground"}>
                {describe(item)}
              </p>
              {item.state === "uploading" && (
                <div
                  role="progressbar"
                  aria-label={`Upload progress for ${item.name}`}
                  aria-valuenow={Math.round(item.progress * 100)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted"
                >
                  <div className="h-full bg-primary" style={{ width: `${item.progress * 100}%` }} />
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
