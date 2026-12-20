"use client";

import { useEffect, useRef, useState } from "react";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function UploadDropzone({
  onFiles,
  disabled,
  hint,
}: {
  onFiles: (files: File[]) => void;
  disabled: boolean;
  hint: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  // A file dropped just outside the zone would otherwise replace the page.
  useEffect(() => {
    const block = (event: DragEvent) => event.preventDefault();
    window.addEventListener("dragover", block);
    window.addEventListener("drop", block);
    return () => {
      window.removeEventListener("dragover", block);
      window.removeEventListener("drop", block);
    };
  }, []);

  function send(list: FileList | null) {
    if (!disabled && list?.length) onFiles(Array.from(list));
  }

  return (
    <div
      data-testid="dropzone"
      onDragOver={(event) => {
        event.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
          setDragging(false);
        }
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        send(event.dataTransfer.files);
      }}
      className={cn(
        "flex flex-col items-center gap-3 rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors",
        dragging ? "border-primary bg-accent" : "border-border",
      )}
    >
      <span className="flex size-12 items-center justify-center rounded-full bg-accent text-accent-foreground">
        <Upload className="size-5" aria-hidden />
      </span>
      <div className="space-y-1">
        <p className="font-medium">Drag and drop files here</p>
        <p className="text-sm text-muted-foreground">{hint}</p>
      </div>
      <Button size="lg" disabled={disabled} onClick={() => input.current?.click()}>
        {disabled ? "Uploading…" : "Choose files"}
      </Button>
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,.txt,.md"
        className="hidden"
        aria-label="Choose files to upload"
        onChange={(event) => {
          send(event.target.files);
          event.target.value = ""; // allow choosing the same file again
        }}
      />
    </div>
  );
}
