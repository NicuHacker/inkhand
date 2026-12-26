// Copy what the in-browser text reader (Tesseract.js) needs into public/ocr, so the page loads it from
// its own origin: by default Tesseract.js would fetch its worker, its WebAssembly core and the language
// files from a CDN, and the app makes no third-party requests. Runs before `dev` and `build`.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const nm = join(web, "node_modules");
const out = join(web, "public", "ocr");

const files = [
  ["tesseract.js/dist/worker.min.js", "worker.min.js"],
  // the reader only uses the LSTM engine; one build per CPU feature level, picked at run time
  ...["lstm", "simd-lstm", "relaxedsimd-lstm"].map((v) => [`tesseract.js-core/tesseract-core-${v}.wasm.js`,
                                                         `core/tesseract-core-${v}.wasm.js`]),
  ...["eng", "ron"].map((l) => [`@tesseract.js-data/${l}/4.0.0_best_int/${l}.traineddata.gz`,
                                `lang/${l}.traineddata.gz`]),
];

for (const [from, to] of files) {
  mkdirSync(dirname(join(out, to)), { recursive: true });
  copyFileSync(join(nm, from), join(out, to));
}
console.log(`ocr-assets: ${files.length} files in public/ocr`);
