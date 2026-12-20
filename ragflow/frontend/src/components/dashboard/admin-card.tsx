"use client";

import { useEffect, useState } from "react";
import { Database, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { demoApi, demoStep, getMe, ocrApi, seedDemo } from "@/lib/api";
import { ocrInBrowser } from "@/lib/ocr";

/** For the administrator only: put the sample documents into the public demo. */
export function AdminCard() {
  const [admin, setAdmin] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getMe().then(
      (me) => active && setAdmin(me.is_admin),
      () => {},
    );
    return () => {
      active = false;
    };
  }, []);

  async function load() {
    setBusy(true);
    setError(null);
    try {
      const seeded = await seedDemo();
      setNote(seeded.documents.map((d) => `${d.file}: ${d.outcome}`).join(" · "));
      let remaining = seeded.remaining;
      let guard = 0;
      while (remaining > 0 && guard++ < 200) {
        setNote(`Preparing the sample documents… ${remaining} left`);
        remaining = (await demoStep()).remaining;
      }
      // Damaged Bengali pages are read by this browser (nothing to install on the server).
      let waiting = seeded.ocr;
      for (const item of waiting) {
        await ocrInBrowser({
          id: item.id,
          api: ocrApi("/api/admin/demo/documents"),
          fetchFile: () => demoApi.fetchFile(item.id),
          onProgress: (p) => setNote(`Reading ${item.file} with OCR on this device: page ${p.page} (${p.done} of ${p.total} done)`),
        });
      }
      if (waiting.length > 0) {
        // The repaired documents are indexed again.
        let again = 1;
        let guard2 = 0;
        while (again > 0 && guard2++ < 200) {
          setNote("Preparing the repaired documents…");
          again = (await demoStep()).remaining;
        }
      }
      waiting = [];
      setNote("The demo is ready. Open /demo to try it.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong.");
    }
    setBusy(false);
  }

  if (!admin) return null;
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-dashed bg-card/50 p-4 sm:flex-row sm:items-center" aria-label="Administrator">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
        <Database className="size-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 text-sm">
        <p className="font-medium">Public demo</p>
        <p className="text-muted-foreground" role="status">{note ?? "Load the sample documents so visitors can try RAGFlow."}</p>
        {error && <p role="alert" className="text-destructive">{error}</p>}
      </div>
      <Button onClick={() => void load()} disabled={busy}>
        {busy && <Loader2 className="animate-spin" aria-hidden />}
        Load sample documents
      </Button>
    </section>
  );
}
