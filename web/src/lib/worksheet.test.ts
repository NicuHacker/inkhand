import { describe, expect, it } from "vitest";
import type { Point, PrintedLine } from "../api/types";
import {
  buildFillRequest, DEFAULT_OUTPUT, layoutReducer, lineFromPoints, loadSaved, newLayout, paragraphs, sortQuad,
  type Action, type Layout,
} from "./worksheet";

const DETECTED: PrintedLine[] = [100, 160, 220].map((y, index) =>
  ({ index, x0: 60, x1: 740, y0: y, y1: y + 2, k: [2 / 680, y - (2 / 680) * 60] }));

const run = (actions: Action[], start: Layout = newLayout()) => actions.reduce(layoutReducer, start);

describe("geometry", () => {
  it("sorts four corners into TL, TR, BR, BL whatever order they were clicked in", () => {
    const tl: Point = [12, 10], tr: Point = [800, 30], br: Point = [790, 1100], bl: Point = [5, 1090];
    expect(sortQuad([br, tl, bl, tr])).toEqual([tl, tr, br, bl]);
    expect(sortQuad([bl, br, tr, tl])).toEqual([tl, tr, br, bl]);
  });

  it("makes a left-to-right line through two points, and refuses steep or tiny ones", () => {
    expect(lineFromPoints([500, 210], [100, 200])).toEqual({ x0: 100, x1: 500, k: [10 / 400, 200 - (10 / 400) * 100] });
    expect(lineFromPoints([100, 100], [120, 400])).toBeNull();   // steeper than 45°
    expect(lineFromPoints([100, 100], [104, 100])).toBeNull();   // a click, not a line
  });

  it("splits text into paragraphs, one per line, ignoring blank ones", () => {
    expect(paragraphs("Ion Popescu\n\n  12 ani \n")).toEqual(["Ion Popescu", "12 ani"]);
  });
});

describe("layoutReducer", () => {
  it("adds a clicked line to the active section and takes it out on a second click", () => {
    const l = run([{ type: "toggleLine", ref: "d1" }, { type: "toggleLine", ref: "d0" }]);
    expect(l.sections[0]!.lines).toEqual(["d1", "d0"]);
    expect(run([{ type: "toggleLine", ref: "d1" }], l).sections[0]!.lines).toEqual(["d0"]);
  });

  it("moves a line to the active section if another section had it", () => {
    const l = run([{ type: "toggleLine", ref: "d0" }, { type: "addSection" }, { type: "toggleLine", ref: "d0" }]);
    expect(l.sections.map((s) => s.lines)).toEqual([[], ["d0"]]);
    expect(l.active).toBe(l.sections[1]!.id);
  });

  it("removes sections but always keeps one", () => {
    let l = run([{ type: "addSection" }]);
    l = run([{ type: "removeSection", id: l.sections[1]!.id }], l);
    expect(l.sections).toHaveLength(1);
    l = run([{ type: "toggleLine", ref: "d2" }, { type: "removeSection", id: l.sections[0]!.id }], l);
    expect(l.sections).toEqual([{ id: "s1", lines: [], text: "", indent: true, size: 1 }]);
  });

  it("draws a line into the active section and forgets it everywhere when removed", () => {
    let l = run([{ type: "drawLine", a: [300, 400], b: [100, 402] }]);
    const id = l.drawn[0]!.id;
    expect(l.drawn[0]).toMatchObject({ x0: 100, x1: 300 });
    expect(l.sections[0]!.lines).toEqual([id]);
    l = run([{ type: "removeDrawn", id }], l);
    expect(l.drawn).toEqual([]);
    expect(l.sections[0]!.lines).toEqual([]);
    expect(run([{ type: "drawLine", a: [100, 100], b: [102, 300] }]).drawn).toEqual([]);   // not a line
  });

  it("collects page corners, sorted, and stops at four", () => {
    const l = run([[790, 1100], [12, 10], [5, 1090], [800, 30], [400, 400]]
      .map((p) => ({ type: "addPagePoint", p: p as Point })));
    expect(l.pageQuad).toEqual([[12, 10], [800, 30], [790, 1100], [5, 1090]]);
    expect(run([{ type: "movePagePoint", i: 0, p: [0, 0] }], l).pageQuad[0]).toEqual([0, 0]);
  });

  it("keeps frames with their own corners and inset", () => {
    let l = run([{ type: "addFrame", pictureId: "a".repeat(32), name: "Picture 1" }]);
    const f = l.frames[0]!.id;
    l = run([[100, 380], [500, 560], [500, 380], [100, 560]].map((p) => ({ type: "addFramePoint", frameId: f, p: p as Point })), l);
    expect(l.frames[0]!.quad).toEqual([[100, 380], [500, 380], [500, 560], [100, 560]]);
    expect(f).toBe(`f-${"a".repeat(32)}`);
    expect(run([{ type: "addFrame", pictureId: "a".repeat(32), name: "again" }], l).frames).toHaveLength(1);
    l = run([{ type: "setFrameInset", frameId: f, inset: 30 }], l);
    expect(l.frames[0]!.inset).toBe(30);
    expect(run([{ type: "resetFrame", frameId: f }], l).frames[0]!.quad).toEqual([]);
    expect(run([{ type: "removeFrame", frameId: f }], l).frames).toEqual([]);
  });
});

describe("buildFillRequest", () => {
  const filled = run([
    { type: "toggleLine", ref: "d2" }, { type: "toggleLine", ref: "d0" },
    { type: "drawLine", a: [100, 40], b: [400, 40] },
    { type: "updateSection", id: "s1", patch: { text: "Prima\n\nA doua", size: 0.9 } },
  ]);

  it("builds the API request: detected indices, drawn lines, paragraphs", () => {
    const plan = buildFillRequest(filled, DETECTED, DEFAULT_OUTPUT, "demo", { preview: false });
    expect(plan.blocking).toEqual([]);
    expect(plan.request).toEqual({
      library_id: "demo",
      sections: [{ lines: [2, 0], line_list: [{ x0: 100, x1: 400, k: [0, 40] }], text: ["Prima", "A doua"],
                   indent: true, spacing_scale: 0.9 }],
      frames: [], page_quad: null, ink: "#161e68", seed: 7, upscale: 2, output: "photo", format: "jpeg",
    });
  });

  it("previews quickly: JPEG at the photo's own size", () => {
    const out = { ...DEFAULT_OUTPUT, format: "pdf" as const };
    expect(buildFillRequest(filled, DETECTED, out, "demo", { preview: true }).request)
      .toMatchObject({ upscale: 1, format: "jpeg" });
  });

  it("explains what is missing", () => {
    expect(buildFillRequest(newLayout(), DETECTED, DEFAULT_OUTPUT, "demo", { preview: true }).blocking[0])
      .toMatch(/Click at least one line/);
    const scan = buildFillRequest(filled, DETECTED, { ...DEFAULT_OUTPUT, output: "a4" }, "demo", { preview: true });
    expect(scan.request).toBeNull();
    expect(scan.blocking[0]).toMatch(/four corners/);
    const withSection = run([{ type: "addSection" }], filled);
    const second = withSection.sections[1]!.id;
    const halfDone = run([{ type: "updateSection", id: second, patch: { text: "rătăcit" } },
                          { type: "addFrame", pictureId: "b".repeat(32), name: "Picture 1" }], withSection);
    const plan = buildFillRequest(halfDone, DETECTED, DEFAULT_OUTPUT, "demo", { preview: true });
    expect(plan.request?.sections).toHaveLength(1);
    expect(plan.warnings).toEqual(["Section 2 has text but no lines, so it is left out.",
                                   "Picture 1 needs all four corners, so it is left out."]);
  });
});

describe("loadSaved", () => {
  it("accepts a saved worksheet and rejects anything else", () => {
    const saved = { worksheetId: "c".repeat(32), layout: newLayout(), output: DEFAULT_OUTPUT };
    expect(loadSaved(JSON.stringify(saved))).toEqual(saved);
    expect(loadSaved(null)).toBeNull();
    expect(loadSaved("{not json")).toBeNull();
    expect(loadSaved(JSON.stringify({ ...saved, worksheetId: "../../etc" }))).toBeNull();
    expect(loadSaved(JSON.stringify({ ...saved, layout: { sections: [] } }))).toBeNull();
  });
});
