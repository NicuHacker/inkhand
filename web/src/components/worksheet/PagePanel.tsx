import { useId, useState } from "react";
import { ApiError, uploadPicture } from "../../api/client";
import type { Worksheet } from "../../api/types";
import { frameIdFor, type Action, type Layout, type Tool } from "../../lib/worksheet";
import { Spinner } from "../icons";
import { Button, Panel, Slider } from "../ui";

/** The page's corners (for a flat scan or an A4 page) and pictures glued into frames. */
export function PagePanel({ ws, layout, tool, dispatch, setTool }: {
  ws: Worksheet;
  layout: Layout;
  tool: Tool;
  dispatch: (a: Action) => void;
  setTool: (t: Tool) => void;
}) {
  const fileId = useId();
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const corners = layout.pageQuad.length;

  async function addPicture(file: File) {
    setUploading(true);
    setError(null);
    try {
      const pic = await uploadPicture(ws.worksheet_id, file);
      const name = `Picture ${layout.frames.length + 1}`;
      dispatch({ type: "addFrame", pictureId: pic.picture_id, name });
      setTool({ kind: "frame", frameId: frameIdFor(pic.picture_id) });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't upload that picture.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <Panel title="Page and pictures">
      <div className="space-y-4 text-sm">
        <div>
          <p className="font-medium text-fg">Page corners</p>
          <p className="mt-0.5 text-xs leading-relaxed text-muted">
            Needed for a flat scan or an A4 page: the four corners of the paper, so the photo can be straightened.
            {corners > 0 && ` ${corners} of 4 set; drag them to adjust.`}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button onClick={() => { dispatch({ type: "setPageQuad", quad: [] }); setTool({ kind: "page" }); }}>
              {corners === 4 ? "Click them again" : "Click the corners"}
            </Button>
            <Button variant="ghost" onClick={() => dispatch({ type: "setPageQuad",
              quad: [[0, 0], [ws.width, 0], [ws.width, ws.height], [0, ws.height]] })}>
              Use the whole photo
            </Button>
            {corners > 0 && <Button variant="ghost" onClick={() => dispatch({ type: "setPageQuad", quad: [] })}>Clear</Button>}
          </div>
        </div>

        <div className="border-t border-line pt-4">
          <p className="font-medium text-fg">Pictures</p>
          <p className="mt-0.5 text-xs leading-relaxed text-muted">
            Glue a picture into a frame on the page: add it, then click the frame's four corners.
          </p>
          {layout.frames.length > 0 && (
            <ul className="mt-2 space-y-2">
              {layout.frames.map((f) => (
                <li key={f.id} className="rounded-lg border border-line px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-fg">{f.name}</span>
                    <span className="text-xs text-muted">{f.quad.length}/4 corners</span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <Button variant="ghost" className="!px-2 text-xs" onClick={() => {
                      dispatch({ type: "resetFrame", frameId: f.id });
                      setTool({ kind: "frame", frameId: f.id });
                    }}>{tool.kind === "frame" && tool.frameId === f.id ? "Click its corners on the photo…"
                        : f.quad.length === 4 ? "Click the corners again" : "Click the corners"}</Button>
                    <Button variant="ghost" className="!px-2 text-xs"
                            onClick={() => dispatch({ type: "removeFrame", frameId: f.id })}>Remove</Button>
                  </div>
                  <div className="mt-1.5">
                    <Slider label="Margin inside the frame" value={f.inset} range={[0, 60, 1]} format={(v) => `${v} px`}
                            onChange={(inset) => dispatch({ type: "setFrameInset", frameId: f.id, inset })} />
                  </div>
                </li>
              ))}
            </ul>
          )}
          <label htmlFor={fileId}
                 className={`mt-2 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-line bg-panel px-3
                             py-1.5 text-sm font-medium text-fg hover:bg-desk/70 ${uploading ? "pointer-events-none opacity-60" : ""}`}>
            {uploading ? <><Spinner /> Uploading…</> : "Add a picture…"}
          </label>
          <input id={fileId} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={uploading}
                 onChange={(e) => {
                   const file = e.target.files?.[0];
                   e.target.value = "";
                   if (file) void addPicture(file);
                 }} />
          {error && <p role="alert" className="mt-2 rounded-lg bg-danger-soft px-3 py-2 text-xs text-danger">{error}</p>}
        </div>
      </div>
    </Panel>
  );
}
