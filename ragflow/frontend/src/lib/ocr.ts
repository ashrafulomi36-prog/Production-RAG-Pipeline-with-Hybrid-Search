import type { OcrApi } from "@/lib/api";

export interface OcrProgress {
  done: number;
  total: number;
  page: number;
}

// The longest side we render at: A4 at 300 dpi is about 8.7 million pixels. Phones get less.
const MAX_PIXELS = 9_000_000;
const DPI_SCALE = 300 / 72;

/**
 * Reads a PDF's damaged pages with Tesseract (WebAssembly) on this device and sends the text
 * to the server, which rebuilds the document. The OCR engine and the Bengali and English data
 * are served by this site itself (public/ocr), so nothing comes from a third-party CDN.
 * Pages already sent are skipped, so a closed tab can carry on later.
 */
export async function ocrInBrowser(options: {
  id: string;
  api: OcrApi;
  fetchFile: () => Promise<ArrayBuffer>;
  onProgress: (progress: OcrProgress) => void;
}): Promise<void> {
  const { id, api, fetchFile, onProgress } = options;
  await api.start(id);
  const { pages, done } = await api.pages(id);
  const todo = pages.filter((page) => !done.includes(page));
  if (todo.length === 0) return;

  let worker: Awaited<ReturnType<typeof import("tesseract.js").createWorker>> | null = null;
  let loading: { destroy(): Promise<void> } | null = null;
  try {
    const [{ createWorker }, pdfjs, data] = await Promise.all([
      import("tesseract.js"),
      import("pdfjs-dist"),
      fetchFile(),
    ]);
    pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
    const origin = window.location.origin;
    worker = await createWorker("ben+eng", 1, {
      workerPath: `${origin}/ocr/worker.min.js`,
      corePath: `${origin}/ocr/core`,
      langPath: `${origin}/ocr/lang`,
      gzip: true,
      logger: () => {},
    });
    const task = pdfjs.getDocument({ data: new Uint8Array(data.slice(0)) });
    loading = task;
    const pdf = await task.promise;

    for (const [index, number] of todo.entries()) {
      onProgress({ done: done.length + index, total: pages.length, page: number });
      const page = await pdf.getPage(number);
      const base = page.getViewport({ scale: 1 });
      const scale = Math.min(DPI_SCALE, Math.sqrt(MAX_PIXELS / (base.width * base.height)));
      const viewport = page.getViewport({ scale });
      const canvas = document.createElement("canvas");
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      await page.render({ canvas, viewport }).promise;
      const { data: result } = await worker.recognize(canvas);
      canvas.width = canvas.height = 0; // give the memory back before the next page
      await api.submit(id, number, result.text);
    }
    onProgress({ done: pages.length, total: pages.length, page: todo[todo.length - 1] });
  } catch (error) {
    // The server learns the run failed, so the document offers a retry instead of waiting forever.
    await api.failed(id).catch(() => {});
    throw error;
  } finally {
    await worker?.terminate().catch(() => {});
    await loading?.destroy().catch(() => {});
  }
}
