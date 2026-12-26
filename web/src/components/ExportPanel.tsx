import { useRef, useState } from "react";
import { ApiError, deleteWorksheet, render, uploadWorksheet, writeOnPaper } from "../api/client";
import type { ExportFormat, Style } from "../api/types";
import { downloadBlob } from "../lib/download";
import { EXPORT_DPI } from "../lib/style";
import { CameraIcon, DownloadIcon, Spinner } from "./icons";
import { Button, Panel } from "./ui";

const FORMATS: { format: ExportFormat; label: string; hint: string }[] = [
  { format: "pdf", label: "PDF", hint: "all pages" },
  { format: "png", label: "PNG", hint: "this page" },
  { format: "jpeg", label: "JPG", hint: "this page" },
];

type Busy = ExportFormat | "paper";

export function ExportPanel({ libraryId, text, style, pageIndex, pageCount, disabled }: {
  libraryId: string;
  text: string;
  style: Style;
  pageIndex: number;
  pageCount: number;
  disabled: boolean;
}) {
  const [busy, setBusy] = useState<Busy | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const photoInput = useRef<HTMLInputElement>(null);

  async function exportAs(format: ExportFormat) {
    setBusy(format);
    setError(null);
    setNote(null);
    try {
      const r = await render({ library_id: libraryId, text, style: { ...style, dpi: EXPORT_DPI }, format,
                               page: pageIndex });
      const name = format === "pdf" ? "inkhand.pdf"
        : `inkhand${r.pageCount > 1 ? `-page-${r.pageIndex + 1}` : ""}.${format === "jpeg" ? "jpg" : "png"}`;
      downloadBlob(r.blob, name);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Export failed.");
    } finally {
      setBusy(null);
    }
  }

  /** Upload a photo of a blank sheet, write the text across it, download it, and forget the photo. */
  async function writeOnPhoto(file: File) {
    setBusy("paper");
    setError(null);
    setNote(null);
    let worksheetId: string | null = null;
    try {
      const sheet = await uploadWorksheet(file);
      worksheetId = sheet.worksheet_id;
      const r = await writeOnPaper(worksheetId, { library_id: libraryId, text, style, page_quad: null,
                                                  format: "jpeg" });
      downloadBlob(r.blob, "inkhand-paper.jpg");
      if (!sheet.sheet) {
        setNote("The edges of the sheet weren't found, so the writing covers the whole photo. "
                + "For the best result, photograph the whole sheet on a darker table.");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Writing on the photo failed.");
    } finally {
      setBusy(null);
      if (worksheetId) void deleteWorksheet(worksheetId).catch(() => {});
    }
  }

  return (
    <Panel title="Export">
      <div className="grid grid-cols-3 gap-2">
        {FORMATS.map(({ format, label, hint }) => (
          <Button key={format} variant={format === "pdf" ? "primary" : "secondary"} disabled={disabled || busy !== null}
                  onClick={() => exportAs(format)} aria-label={`Download ${label}, ${hint}`}
                  className="flex-col !gap-0 !rounded-xl py-2.5">
            <span className="inline-flex items-center gap-1.5">
              {busy === format ? <Spinner /> : <DownloadIcon />} {label}
            </span>
            <span className="text-xs font-normal opacity-75">
              {hint === "this page" && pageCount > 1 ? `page ${pageIndex + 1}` : hint}
            </span>
          </Button>
        ))}
      </div>
      <Button disabled={disabled || busy !== null} onClick={() => photoInput.current?.click()}
              className="mt-2 w-full flex-col !gap-0 !rounded-xl py-2.5">
        <span className="inline-flex items-center gap-1.5">
          {busy === "paper" ? <Spinner /> : <CameraIcon />} On a Photo of Your Paper
        </span>
        <span className="text-xs font-normal opacity-75">written on a sheet you photographed</span>
      </Button>
      <input ref={photoInput} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1}
             aria-label="Choose a photo of a blank sheet"
             onChange={(e) => {
               const file = e.target.files?.[0];
               e.target.value = "";
               if (file) void writeOnPhoto(file);
             }} />
      <p className="mt-2 text-xs text-muted">Exports are rendered at {EXPORT_DPI} dpi, ready to print.</p>
      {note && <p role="status" className="mt-2 rounded-lg bg-fill px-3 py-2 text-sm text-fg">{note}</p>}
      {error && <p role="alert" className="mt-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}
    </Panel>
  );
}
