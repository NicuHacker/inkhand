import { useEffect, useReducer, useState } from "react";
import { ApiError, fillWorksheet, worksheetPhotoUrl } from "../../api/client";
import type { Library, Worksheet } from "../../api/types";
import { downloadBlob } from "../../lib/download";
import {
  buildFillRequest, DEFAULT_OUTPUT, layoutReducer, newLayout, sectionColor, STORAGE_KEY,
  type Output, type Saved, type Tool,
} from "../../lib/worksheet";
import { Button } from "../ui";
import { describeFit, OutputPanel } from "./OutputPanel";
import { PagePanel } from "./PagePanel";
import { PhotoCanvas } from "./PhotoCanvas";
import { SectionsPanel } from "./SectionsPanel";

const EXT = { jpeg: "jpg", png: "png", pdf: "pdf" } as const;
const NAME = { photo: "worksheet", scan: "worksheet-scan", a4: "worksheet-a4" } as const;

function ToolHint({ tool, sectionNo, frameName, pageCorners, frameCorners, onCancel }: {
  tool: Tool;
  sectionNo: number;
  frameName: string;
  pageCorners: number;
  frameCorners: number;
  onCancel: () => void;
}) {
  const text = tool.kind === "lines"
    ? <>Click a line to give it to <span className="font-semibold" style={{ color: sectionColor(sectionNo - 1) }}>
        section {sectionNo}</span>; click it again to take it back.</>
    : tool.kind === "draw"
      ? (tool.start ? "Now click where the line ends." : "Click where the missing line starts.")
      : tool.kind === "page"
        ? `Click the four corners of the paper (${pageCorners} of 4).`
        : `Click the four corners of the frame for ${frameName} (${frameCorners} of 4).`;
  return (
    <div role="status" className="mb-2 flex min-h-9 items-center justify-between gap-3 rounded-xl bg-panel px-3.5 py-2 text-sm text-fg shadow-sm">
      <span>{text}</span>
      {tool.kind !== "lines" && <Button variant="ghost" className="!py-0.5" onClick={onCancel}>Cancel (Esc)</Button>}
    </div>
  );
}

/** Worksheet mode once a photo is uploaded: pick lines, type, place corners, preview, download. */
export function WorksheetEditor({ ws, library, initial, onStartOver, onRemove }: {
  ws: Worksheet;
  library: Library;
  initial: Saved | null;
  onStartOver: () => void;
  onRemove: () => void;
}) {
  const [layout, dispatch] = useReducer(layoutReducer, initial?.layout ?? newLayout());
  const [output, setOutput] = useState<Output>(initial?.output ?? DEFAULT_OUTPUT);
  const [tool, setTool] = useState<Tool>({ kind: "lines" });
  const [view, setView] = useState<"page" | "written">("page");
  const [result, setResult] = useState<{ key: string; url: string; log: string } | null>(null);
  const [busy, setBusy] = useState<"preview" | "download" | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Remember the work in this browser, so a reload picks up where you left off.
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ worksheetId: ws.worksheet_id, layout, output } satisfies Saved));
    } catch {
      // storage full or disabled
    }
  }, [ws.worksheet_id, layout, output]);

  useEffect(() => {
    if (!result) return;
    const url = result.url;
    return () => URL.revokeObjectURL(url);
  }, [result]);

  useEffect(() => {
    if (tool.kind === "lines") return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setTool({ kind: "lines" });
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tool.kind]);

  const previewPlan = buildFillRequest(layout, ws.lines, output, library.id, { preview: true });
  const downloadPlan = buildFillRequest(layout, ws.lines, output, library.id, { preview: false });
  const previewKey = previewPlan.request ? JSON.stringify(previewPlan.request) : null;
  const stale = result !== null && result.key !== previewKey;

  async function run(kind: "preview" | "download") {
    const req = (kind === "preview" ? previewPlan : downloadPlan).request;
    if (!req) return;
    setBusy(kind);
    setError(null);
    try {
      const { blob, log } = await fillWorksheet(ws.worksheet_id, req);
      if (kind === "preview") {
        setResult({ key: JSON.stringify(req), url: URL.createObjectURL(blob), log });
        setView("written");
      } else {
        downloadBlob(blob, `${NAME[output.output]}.${EXT[output.format]}`);
      }
    } catch (err) {
      setError(err instanceof ApiError ? (err.status === 0 ? "Lost the connection to the inkhand API." : err.message)
        : "Something went wrong.");
    } finally {
      setBusy(null);
    }
  }

  const activeNo = layout.sections.findIndex((s) => s.id === layout.active) + 1;
  const frame = tool.kind === "frame" ? layout.frames.find((f) => f.id === tool.frameId) : undefined;
  const aspect = ws.width / ws.height;

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_minmax(340px,400px)]">
      <section aria-label="Worksheet" className="min-w-0 lg:sticky lg:top-20">
        <div className="mx-auto" style={{ width: `min(100%, calc((100dvh - 12rem) * ${aspect}))` }}>
          <div className="mb-3 inline-flex items-center rounded-lg bg-fill p-0.5 text-[13px] font-medium" role="tablist" aria-label="View">
            {(["page", "written"] as const).map((v) => (
              <button key={v} type="button" role="tab" aria-selected={view === v}
                      disabled={v === "written" && !result} onClick={() => setView(v)}
                      className={`rounded-md px-3.5 py-1 text-fg transition-[background-color,box-shadow] duration-200
                                  disabled:cursor-not-allowed disabled:opacity-40 ${view === v
                                  ? "bg-segment shadow-[0_3px_8px_rgb(0_0_0/0.12),0_3px_1px_rgb(0_0_0/0.04)]" : ""}`}>
                {v === "page" ? "Your page" : "Written"}
                {v === "written" && stale && <span className="ml-1.5 text-xs text-warn">(out of date)</span>}
              </button>
            ))}
          </div>

          {view === "written" && result ? (
            <img src={result.url} alt="Your page with the handwriting written on it"
                 className="w-full rounded-lg bg-white shadow-md" />
          ) : (
            <>
              <ToolHint tool={tool} sectionNo={activeNo} frameName={frame?.name ?? "the picture"}
                        pageCorners={layout.pageQuad.length} frameCorners={frame?.quad.length ?? 0}
                        onCancel={() => setTool({ kind: "lines" })} />
              <PhotoCanvas ws={ws} photoUrl={worksheetPhotoUrl(ws.worksheet_id)} layout={layout} tool={tool}
                           dispatch={dispatch} setTool={(t) => { setTool(t); setView("page"); }} />
              <p className="mt-2 text-xs text-muted">
                {ws.lines.length} printed line{ws.lines.length === 1 ? "" : "s"} found. Dashed blue ones are free.
              </p>
            </>
          )}
        </div>
      </section>

      <div className="space-y-4">
        <SectionsPanel layout={layout} detected={ws.lines} dispatch={dispatch}
                       onDrawLine={() => { setTool({ kind: "draw", start: null }); setView("page"); }} />
        <PagePanel ws={ws} layout={layout} tool={tool} dispatch={dispatch}
                   setTool={(t) => { setTool(t); setView("page"); }} />
        <OutputPanel output={output} onChange={(patch) => setOutput((o) => ({ ...o, ...patch }))}
                     plan={downloadPlan} busy={busy} onPreview={() => run("preview")} onDownload={() => run("download")}
                     fit={result && !stale ? describeFit(result.log) : []} error={error}
                     onStartOver={onStartOver} onRemove={onRemove} />
      </div>
    </div>
  );
}
