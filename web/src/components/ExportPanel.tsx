import { useState } from "react";
import { ApiError, render } from "../api/client";
import type { ExportFormat, Style } from "../api/types";
import { downloadBlob } from "../lib/download";
import { EXPORT_DPI } from "../lib/style";
import { DownloadIcon, Spinner } from "./icons";
import { Button, Panel } from "./ui";

const FORMATS: { format: ExportFormat; label: string; hint: string }[] = [
  { format: "pdf", label: "PDF", hint: "all pages" },
  { format: "png", label: "PNG", hint: "this page" },
  { format: "jpeg", label: "JPG", hint: "this page" },
];

export function ExportPanel({ libraryId, text, style, pageIndex, pageCount, disabled }: {
  libraryId: string;
  text: string;
  style: Style;
  pageIndex: number;
  pageCount: number;
  disabled: boolean;
}) {
  const [busy, setBusy] = useState<ExportFormat | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function exportAs(format: ExportFormat) {
    setBusy(format);
    setError(null);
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
      <p className="mt-2 text-xs text-muted">Exports are rendered at {EXPORT_DPI} dpi, ready to print.</p>
      {error && <p role="alert" className="mt-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}
    </Panel>
  );
}
