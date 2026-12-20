"use client";

import { useState } from "react";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { ApiError, deleteDocument, type DocumentItem } from "@/lib/api";

/** Mount only while a deletion is being confirmed, so state starts fresh. */
export function DeleteDocumentDialog({
  item,
  onClose,
  onDeleted,
}: {
  item: DocumentItem;
  onClose: () => void;
  onDeleted: (item: DocumentItem) => void;
}) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setDeleting(true);
    setError(null);
    try {
      await deleteDocument(item.id);
      onDeleted(item);
    } catch (caught) {
      // Already gone (deleted in another tab) counts as success.
      if (caught instanceof ApiError && caught.status === 404) {
        onDeleted(item);
        return;
      }
      setError(caught instanceof Error ? caught.message : "Delete failed.");
      setDeleting(false);
    }
  }

  return (
    <AlertDialog open onOpenChange={(open) => !open && !deleting && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete document?</AlertDialogTitle>
          <AlertDialogDescription className="wrap-anywhere">
            “{item.original_filename}” and its extracted text will be
            permanently removed.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={deleting}>Cancel</AlertDialogCancel>
          <Button variant="destructive" onClick={confirm} disabled={deleting}>
            {deleting ? "Deleting…" : "Delete"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
