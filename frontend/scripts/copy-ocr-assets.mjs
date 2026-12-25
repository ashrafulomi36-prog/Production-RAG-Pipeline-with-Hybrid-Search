// Copies the OCR engine (tesseract.js) from node_modules into public/ocr so the site serves it
// itself: no third-party CDN. Runs before `next dev` and `next build` (see package.json).
import { copyFileSync, mkdirSync, readdirSync } from "node:fs";

const out = "public/ocr";
mkdirSync(`${out}/core`, { recursive: true });
copyFileSync("node_modules/tesseract.js/dist/worker.min.js", `${out}/worker.min.js`);
// Only the LSTM engines: that is what the language data needs.
for (const file of readdirSync("node_modules/tesseract.js-core")) {
  if (/^tesseract-core(-simd|-relaxedsimd)?-lstm\.wasm(\.js)?$/.test(file)) {
    copyFileSync(`node_modules/tesseract.js-core/${file}`, `${out}/core/${file}`);
  }
}
console.log("OCR files copied to public/ocr");
