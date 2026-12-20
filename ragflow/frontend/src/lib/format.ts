export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

import type { FileType } from "@/lib/api";

/** "Page 4", "Pages 4–5", or the chunk number for text files. */
export function pageLabel(start: number | null, end: number | null, chunk?: number): string {
  if (start === null) return chunk === undefined ? "Text" : `Part ${chunk + 1}`;
  return end === null || end === start ? `Page ${start}` : `Pages ${start}–${end}`;
}

export function fileTypeOf(filename: string): FileType {
  const extension = filename.slice(filename.lastIndexOf(".") + 1).toLowerCase();
  return extension === "pdf" ? "pdf" : extension === "md" ? "md" : "txt";
}
