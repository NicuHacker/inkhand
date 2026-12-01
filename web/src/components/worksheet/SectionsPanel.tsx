import { useId } from "react";
import type { PrintedLine } from "../../api/types";
import { detectedRef, paragraphs, sectionColor, yAt, type Action, type Layout } from "../../lib/worksheet";
import { Button, Panel, Slider } from "../ui";

function lineName(ref: string, layout: Layout): string {
  if (ref.startsWith("d")) return `Line ${Number(ref.slice(1)) + 1}`;
  return `Drawn line ${layout.drawn.findIndex((l) => l.id === ref) + 1}`;
}

/** Sections: which lines each one writes on, and what it says. Also the keyboard way to pick lines. */
export function SectionsPanel({ layout, detected, dispatch, onDrawLine }: {
  layout: Layout;
  detected: PrintedLine[];
  dispatch: (a: Action) => void;
  onDrawLine: () => void;
}) {
  const textId = useId();
  const addId = useId();
  const taken = new Set(layout.sections.flatMap((s) => s.lines));

  return (
    <Panel title="What to write" actions={<Button variant="ghost" onClick={() => dispatch({ type: "addSection" })}>+ Section</Button>}>
      <p className="mb-3 text-xs leading-relaxed text-muted">
        Click lines on the photo to give them to the selected section, then type its text: one paragraph per
        line of the box. Long text wraps onto the next line and shrinks if it has to.
      </p>
      <ul className="space-y-2">
        {layout.sections.map((s, n) => {
          const active = s.id === layout.active;
          const color = sectionColor(n);
          const paras = paragraphs(s.text);
          return (
            <li key={s.id} className={`rounded-lg border bg-panel ${active ? "border-accent shadow-sm" : "border-line"}`}
                style={{ borderLeft: `4px solid ${color}` }}>
              <div className="flex items-center justify-between gap-2 px-3 py-2">
                <button type="button" onClick={() => dispatch({ type: "setActive", id: s.id })}
                        aria-pressed={active} className="flex-1 text-left">
                  <span className="text-sm font-semibold text-fg">Section {n + 1}</span>
                  <span className="ml-2 text-xs text-muted">
                    {s.lines.length} line{s.lines.length === 1 ? "" : "s"}
                    {!active && paras[0] && <> · “{paras[0].slice(0, 28)}{paras[0].length > 28 ? "…" : ""}”</>}
                  </span>
                </button>
                <Button variant="ghost" className="!px-2" aria-label={`Remove section ${n + 1}`}
                        onClick={() => dispatch({ type: "removeSection", id: s.id })}>✕</Button>
              </div>

              {active && (
                <div className="space-y-3 border-t border-line px-3 pb-3 pt-2.5">
                  <div>
                    <label htmlFor={textId} className="mb-1 block text-xs font-medium text-muted">Text</label>
                    <textarea id={textId} rows={4} value={s.text} placeholder="One paragraph per line"
                              onChange={(e) => dispatch({ type: "updateSection", id: s.id, patch: { text: e.target.value } })}
                              className="block w-full resize-y rounded-lg border border-line bg-panel px-2.5 py-1.5 text-sm
                                         text-fg placeholder:text-muted/70 focus:border-accent focus:outline-none" />
                  </div>

                  <div>
                    <p className="mb-1 text-xs font-medium text-muted">Lines</p>
                    {s.lines.length === 0 ? (
                      <p className="text-xs text-muted">None yet: click lines on the photo.</p>
                    ) : (
                      <ul className="flex flex-wrap gap-1.5">
                        {s.lines.map((ref) => (
                          <li key={ref} className="flex items-center gap-1 rounded-full bg-desk px-2 py-0.5 text-xs text-fg">
                            {lineName(ref, layout)}
                            <button type="button" aria-label={`Take ${lineName(ref, layout)} out of section ${n + 1}`}
                                    className="text-muted hover:text-fg"
                                    onClick={() => dispatch(ref.startsWith("c")
                                      ? { type: "removeDrawn", id: ref } : { type: "toggleLine", ref })}>
                              ✕
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <label htmlFor={addId} className="sr-only">Add a detected line</label>
                      <select id={addId} value="" onChange={(e) => e.target.value && dispatch({ type: "toggleLine", ref: e.target.value })}
                              className="rounded-lg border border-line bg-panel px-2 py-1 text-xs text-fg">
                        <option value="">Add a line…</option>
                        {detected.map((l) => {
                          const ref = detectedRef(l.index);
                          return (
                            <option key={ref} value={ref} disabled={s.lines.includes(ref)}>
                              Line {l.index + 1} (y ≈ {Math.round(yAt(l.k, (l.x0 + l.x1) / 2))})
                              {taken.has(ref) && !s.lines.includes(ref) ? " · in another section" : ""}
                            </option>
                          );
                        })}
                      </select>
                      <Button variant="ghost" className="!px-2 text-xs" onClick={onDrawLine}>
                        Draw a missing line
                      </Button>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <input id={`${textId}-indent`} type="checkbox" checked={s.indent} className="size-4 accent-accent"
                           onChange={(e) => dispatch({ type: "updateSection", id: s.id, patch: { indent: e.target.checked } })} />
                    <label htmlFor={`${textId}-indent`} className="text-sm text-fg">Indent the first line</label>
                  </div>
                  <Slider label="Writing size" value={s.size} range={[0.6, 1.4, 0.05]}
                          format={(v) => `${Math.round(v * 100)}%`}
                          onChange={(size) => dispatch({ type: "updateSection", id: s.id, patch: { size } })} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
