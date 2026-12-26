import { type ReadLine, textFromLines } from "./ocrText";

/**
 * Read the text in a photo, entirely in the browser: the photo never leaves the page. Tesseract.js is
 * loaded only when first needed, and its worker, WebAssembly core and language files (Romanian and
 * English) come from this site's own /ocr folder (see scripts/ocr-assets.mjs), never from a CDN.
 */
export interface ReadProgress {
  /** "loading" while the reader gets ready, "reading" while it reads the photo. */
  stage: "loading" | "reading";
  /** 0..1 within the stage. */
  progress: number;
}

const asset = (path: string) => new URL(`${import.meta.env.BASE_URL}ocr/${path}`, window.location.href).href;

export async function readPhotoText(photo: Blob, onProgress?: (p: ReadProgress) => void): Promise<string> {
  const { createWorker, OEM } = await import("tesseract.js");
  const worker = await createWorker(["ron", "eng"], OEM.LSTM_ONLY, {
    workerPath: asset("worker.min.js"),
    corePath: asset("core"),
    langPath: asset("lang"),
    gzip: true,
    workerBlobURL: false,
    logger: (m) => onProgress?.({ stage: m.status === "recognizing text" ? "reading" : "loading",
                                  progress: m.progress }),
  });
  try {
    const { data } = await worker.recognize(photo, {}, { blocks: true, text: false });
    const lines: ReadLine[] = (data.blocks ?? []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines));
    return textFromLines(lines);
  } finally {
    await worker.terminate();
  }
}
