import { useId, useRef, useState } from "react";
import { type ReadProgress, readPhotoText } from "../lib/ocr";
import { withReadText } from "../lib/ocrText";
import { SAMPLE_TEXT } from "../lib/style";
import { Spinner } from "./icons";
import { Button, Panel } from "./ui";

function progressLabel(p: ReadProgress | null): string {
  if (!p || p.stage === "loading") return "Getting the text reader ready…";
  return `Reading the photo… ${Math.round(p.progress * 100)}%`;
}

export function TextPanel({ text, maxChars, onChange }: {
  text: string;
  maxChars: number;
  onChange: (text: string) => void;
}) {
  const id = useId();
  const counterId = useId();
  const photoInput = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState<ReadProgress | null | false>(false);   // false: idle
  const [readError, setReadError] = useState<string | null>(null);
  const over = text.length > maxChars;
  const busy = reading !== false;

  /** Read the text in a photo, in the browser, and put it in the box. */
  async function readPhoto(file: File) {
    setReading(null);
    setReadError(null);
    try {
      const read = await readPhotoText(file, setReading);
      if (read) onChange(withReadText(text, read, SAMPLE_TEXT));
      else setReadError("No text was found in that photo. Try a sharper, closer photo of printed text.");
    } catch {
      setReadError("The photo could not be read.");
    } finally {
      setReading(false);
    }
  }

  return (
    <Panel title="Text" actions={
      <div className="flex gap-1">
        <Button variant="ghost" onClick={() => photoInput.current?.click()} disabled={busy}>From Photo</Button>
        <Button variant="ghost" onClick={() => onChange(SAMPLE_TEXT)} disabled={text === SAMPLE_TEXT}>Sample</Button>
        <Button variant="ghost" onClick={() => onChange("")} disabled={text === ""}>Clear</Button>
      </div>
    }>
      <input ref={photoInput} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1}
             aria-label="Choose a photo to read the text from"
             onChange={(e) => {
               const file = e.target.files?.[0];
               e.target.value = "";
               if (file) void readPhoto(file);
             }} />
      <label htmlFor={id} className="sr-only">Text to write by hand</label>
      <textarea
        id={id}
        value={text}
        onChange={(e) => onChange(e.target.value)}
        rows={9}
        spellCheck
        readOnly={busy}
        aria-describedby={counterId}
        aria-invalid={over}
        placeholder="Type or paste anything…"
        className="block w-full resize-y rounded-lg bg-fill px-3.5 py-2.5 text-[17px] leading-[1.47]
                   text-fg placeholder:text-muted focus:bg-panel focus:outline-none focus:ring-3 focus:ring-accent/40"
      />
      {busy && (
        <p role="status" className="mt-2 flex items-center gap-2 text-sm text-muted">
          <Spinner /> {progressLabel(reading)}
        </p>
      )}
      {readError && <p role="alert" className="mt-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{readError}</p>}
      <p id={counterId} className={`mt-1.5 text-right text-xs tabular-nums ${over ? "text-danger" : "text-muted"}`}>
        {over && "Too long to write: shorten it. "}
        {text.length.toLocaleString()} / {maxChars.toLocaleString()}
      </p>
    </Panel>
  );
}
