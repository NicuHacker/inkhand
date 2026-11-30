import { useId, useState, type DragEvent } from "react";
import { Spinner } from "../icons";
import { Panel } from "../ui";

/** Step one of worksheet mode: a photo of the page to fill in. */
export function UploadCard({ maxMb, ttlDays, busy, error, onFile }: {
  maxMb: number;
  ttlDays: number;
  busy: boolean;
  error: string | null;
  onFile: (file: File) => void;
}) {
  const inputId = useId();
  const [over, setOver] = useState(false);

  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setOver(false);
    const file = e.dataTransfer.files[0];
    if (file && !busy) onFile(file);
  };

  return (
    <div className="mx-auto max-w-2xl">
      <Panel title="Fill in a worksheet">
        <ol className="mb-5 list-inside list-decimal space-y-1 text-sm leading-relaxed text-muted">
          <li>Take a photo of the page you need to fill in, straight on and well lit.</li>
          <li>Click the printed lines you want to write on, and type what goes there.</li>
          <li>Download it as a photo, a flattened scan, or an A4 page ready to print.</li>
        </ol>

        <label
          htmlFor={inputId}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed
                      px-6 py-12 text-center transition
                      ${over ? "border-accent bg-accent-soft" : "border-line bg-desk/40 hover:bg-desk/70"}
                      ${busy ? "pointer-events-none opacity-70" : ""}`}
        >
          {busy ? (
            <span role="status" className="flex items-center gap-2 text-fg"><Spinner /> Uploading and finding the lines…</span>
          ) : (
            <>
              <span className="text-base font-medium text-fg">Choose a photo of the page</span>
              <span className="text-sm text-muted">or drop it here · JPG or PNG, up to {maxMb} MB</span>
            </>
          )}
        </label>
        <input id={inputId} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy}
               onChange={(e) => {
                 const file = e.target.files?.[0];
                 e.target.value = "";
                 if (file) onFile(file);
               }} />

        {error && <p role="alert" className="mt-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}

        <p className="mt-4 text-xs leading-relaxed text-muted">
          The photo goes only to your inkhand API. It is stored without its metadata (no location, no camera
          details) under a random id, and deleted after {ttlDays} days, or sooner when you remove it.
        </p>
      </Panel>
    </div>
  );
}
