// Worksheet mode, without React: what you picked on the photo, and turning it into a fill request.
// Every coordinate is in the photo's own pixels, the same space the API uses.

import type { FillFormat, FillOutput, FillRequest, LineIn, Point, PrintedLine } from "../api/types";

/** A line you drew yourself, for an answer line the API did not find (e.g. a short date field). */
export interface DrawnLine extends LineIn {
  id: string;
}

/** Text that goes on a group of lines. `lines` holds refs: "d3" = detected line 3, "c2" = drawn line c2. */
export interface Section {
  id: string;
  lines: string[];
  text: string;
  indent: boolean;
  /** Writing size relative to the line spacing (the API's spacing_scale). */
  size: number;
}

/** A picture glued into a frame: its four corners, in click order until there are four, then TL TR BR BL. */
export interface Frame {
  id: string;
  pictureId: string;
  name: string;
  quad: Point[];
  inset: number;
}

export interface Layout {
  sections: Section[];
  active: string;
  drawn: DrawnLine[];
  pageQuad: Point[];
  frames: Frame[];
  nextId: number;
}

export interface Output {
  output: FillOutput;
  format: FillFormat;
  ink: string;
  seed: number;
}

/** Colours for sections on the photo. Lines nobody has picked yet are drawn dashed in AVAILABLE. */
export const SECTION_COLORS = ["#2563eb", "#ea580c", "#16a34a", "#c026d3", "#dc2626", "#ca8a04"];
export const AVAILABLE = "#0ea5e9";

export const sectionColor = (i: number) => SECTION_COLORS[i % SECTION_COLORS.length]!;

/** What a click on the photo does right now. */
export type Tool =
  | { kind: "lines" }
  | { kind: "draw"; start: Point | null }
  | { kind: "page" }
  | { kind: "frame"; frameId: string };

export const DEFAULT_OUTPUT: Output = { output: "photo", format: "jpeg", ink: "#161e68", seed: 7 };

export function newLayout(): Layout {
  return { sections: [blankSection("s1")], active: "s1", drawn: [], pageQuad: [], frames: [], nextId: 2 };
}

function blankSection(id: string): Section {
  return { id, lines: [], text: "", indent: true, size: 1 };
}

export const detectedRef = (index: number) => `d${index}`;

/** Each uploaded picture gets one frame, so the frame's id follows from the picture's. */
export const frameIdFor = (pictureId: string) => `f-${pictureId}`;

// -- geometry ----------------------------------------------------------------------------------

export const yAt = (k: readonly [number, number], x: number) => k[0] * x + k[1];

/** A line through two clicked points, left to right. Null if they are (almost) one above the other. */
export function lineFromPoints(a: Point, b: Point): LineIn | null {
  const [p, q] = a[0] <= b[0] ? [a, b] : [b, a];
  const dx = q[0] - p[0];
  if (dx < 8 || Math.abs(q[1] - p[1]) > dx) return null;     // too short, or steeper than 45°
  const slope = (q[1] - p[1]) / dx;
  return { x0: p[0], x1: q[0], k: [slope, p[1] - slope * p[0]] };
}

/** Four corners in any order -> top-left, top-right, bottom-right, bottom-left (what the API expects). */
export function sortQuad(points: Point[]): Point[] {
  if (points.length !== 4) return points;
  const byY = [...points].sort((a, b) => a[1] - b[1]);
  const [tl, tr] = byY.slice(0, 2).sort((a, b) => a[0] - b[0]);
  const [bl, br] = byY.slice(2).sort((a, b) => a[0] - b[0]);
  return [tl!, tr!, br!, bl!];
}

export function clampPoint([x, y]: Point, width: number, height: number): Point {
  return [Math.round(Math.min(width, Math.max(0, x))), Math.round(Math.min(height, Math.max(0, y)))];
}

/** Where a line's ref points: a detected line or a drawn one. */
export function resolveLine(ref: string, detected: PrintedLine[], drawn: DrawnLine[]): LineIn | null {
  if (ref.startsWith("d")) {
    const d = detected[Number(ref.slice(1))];
    return d ? { x0: d.x0, x1: d.x1, k: d.k } : null;
  }
  return drawn.find((l) => l.id === ref) ?? null;
}

// -- editing -----------------------------------------------------------------------------------

export type Action =
  | { type: "toggleLine"; ref: string }
  | { type: "addSection" }
  | { type: "removeSection"; id: string }
  | { type: "setActive"; id: string }
  | { type: "updateSection"; id: string; patch: Partial<Omit<Section, "id" | "lines">> }
  | { type: "drawLine"; a: Point; b: Point }
  | { type: "removeDrawn"; id: string }
  | { type: "addPagePoint"; p: Point }
  | { type: "movePagePoint"; i: number; p: Point }
  | { type: "setPageQuad"; quad: Point[] }
  | { type: "addFrame"; pictureId: string; name: string }
  | { type: "resetFrame"; frameId: string }
  | { type: "addFramePoint"; frameId: string; p: Point }
  | { type: "moveFramePoint"; frameId: string; i: number; p: Point }
  | { type: "setFrameInset"; frameId: string; inset: number }
  | { type: "removeFrame"; frameId: string }
  | { type: "reset" };

const withoutRef = (sections: Section[], ref: string) =>
  sections.map((s) => (s.lines.includes(ref) ? { ...s, lines: s.lines.filter((r) => r !== ref) } : s));

export function layoutReducer(state: Layout, action: Action): Layout {
  switch (action.type) {
    case "toggleLine": {
      // A line belongs to one section at most: clicking it moves it to the active section,
      // or takes it out if it is already there.
      const active = state.sections.find((s) => s.id === state.active);
      if (!active) return state;
      const inActive = active.lines.includes(action.ref);
      const sections = withoutRef(state.sections, action.ref).map((s) =>
        s.id === state.active && !inActive ? { ...s, lines: [...s.lines, action.ref] } : s);
      return { ...state, sections };
    }
    case "addSection": {
      const id = `s${state.nextId}`;
      return { ...state, sections: [...state.sections, blankSection(id)], active: id, nextId: state.nextId + 1 };
    }
    case "removeSection": {
      if (state.sections.length === 1) return { ...state, sections: [blankSection(state.sections[0]!.id)] };
      const sections = state.sections.filter((s) => s.id !== action.id);
      const active = state.active === action.id ? sections[sections.length - 1]!.id : state.active;
      return { ...state, sections, active };
    }
    case "setActive":
      return state.sections.some((s) => s.id === action.id) ? { ...state, active: action.id } : state;
    case "updateSection":
      return { ...state, sections: state.sections.map((s) => (s.id === action.id ? { ...s, ...action.patch } : s)) };
    case "drawLine": {
      const line = lineFromPoints(action.a, action.b);
      if (!line) return state;
      const id = `c${state.nextId}`;
      const sections = state.sections.map((s) => (s.id === state.active ? { ...s, lines: [...s.lines, id] } : s));
      return { ...state, drawn: [...state.drawn, { id, ...line }], sections, nextId: state.nextId + 1 };
    }
    case "removeDrawn":
      return { ...state, drawn: state.drawn.filter((l) => l.id !== action.id),
               sections: withoutRef(state.sections, action.id) };
    case "addPagePoint":
      if (state.pageQuad.length >= 4) return state;
      return { ...state, pageQuad: sortQuad([...state.pageQuad, action.p]) };
    case "movePagePoint":
      return { ...state, pageQuad: state.pageQuad.map((p, i) => (i === action.i ? action.p : p)) };
    case "setPageQuad":
      return { ...state, pageQuad: sortQuad(action.quad) };
    case "addFrame": {
      const id = frameIdFor(action.pictureId);
      if (state.frames.some((f) => f.id === id)) return state;
      return { ...state, frames: [...state.frames, { id, pictureId: action.pictureId, name: action.name, quad: [],
                                                     inset: 14 }] };
    }
    case "resetFrame":
      return { ...state, frames: state.frames.map((f) => (f.id === action.frameId ? { ...f, quad: [] } : f)) };
    case "addFramePoint":
      return { ...state, frames: state.frames.map((f) => (f.id === action.frameId && f.quad.length < 4
        ? { ...f, quad: sortQuad([...f.quad, action.p]) } : f)) };
    case "moveFramePoint":
      return { ...state, frames: state.frames.map((f) => (f.id === action.frameId
        ? { ...f, quad: f.quad.map((p, i) => (i === action.i ? action.p : p)) } : f)) };
    case "setFrameInset":
      return { ...state, frames: state.frames.map((f) => (f.id === action.frameId ? { ...f, inset: action.inset } : f)) };
    case "removeFrame":
      return { ...state, frames: state.frames.filter((f) => f.id !== action.frameId) };
    case "reset":
      return newLayout();
  }
}

// -- the request -------------------------------------------------------------------------------

/** Paragraphs from a text box: one per line, blank lines ignored (each would waste an answer line). */
export function paragraphs(text: string): string[] {
  return text.split("\n").map((p) => p.trim()).filter(Boolean);
}

export interface Plan {
  request: FillRequest | null;
  /** Reasons it cannot be written yet. */
  blocking: string[];
  /** Things that will be left out. */
  warnings: string[];
}

export function buildFillRequest(layout: Layout, detected: PrintedLine[], out: Output, libraryId: string,
                                 opts: { preview: boolean }): Plan {
  const blocking: string[] = [];
  const warnings: string[] = [];
  const sections = layout.sections.flatMap((s, n) => {
    const text = paragraphs(s.text);
    if (s.lines.length === 0 && text.length === 0) return [];
    if (s.lines.length === 0) {
      warnings.push(`Section ${n + 1} has text but no lines, so it is left out.`);
      return [];
    }
    if (text.length === 0) {
      warnings.push(`Section ${n + 1} has lines but no text, so it is left out.`);
      return [];
    }
    const lines = s.lines.filter((r) => r.startsWith("d")).map((r) => Number(r.slice(1)))
      .filter((i) => i >= 0 && i < detected.length);
    const line_list = s.lines.filter((r) => r.startsWith("c")).flatMap((r) => {
      const l = layout.drawn.find((d) => d.id === r);
      return l ? [{ x0: l.x0, x1: l.x1, k: l.k }] : [];
    });
    return [{ lines, line_list, text, indent: s.indent, spacing_scale: s.size }];
  });
  if (sections.length === 0) blocking.push("Click at least one line on the photo and type what goes on it.");

  const frames = layout.frames.flatMap((f) => {
    if (f.quad.length === 4) return [{ picture_id: f.pictureId, quad: f.quad, inset: f.inset }];
    warnings.push(`${f.name} needs all four corners, so it is left out.`);
    return [];
  });

  const hasPage = layout.pageQuad.length === 4;
  if (out.output !== "photo" && !hasPage) {
    blocking.push("A scan or A4 page needs the page's four corners: choose “Page corners” and click them.");
  }

  if (blocking.length) return { request: null, blocking, warnings };
  return {
    request: {
      library_id: libraryId,
      sections,
      frames,
      page_quad: hasPage ? layout.pageQuad : null,
      ink: out.ink,
      seed: out.seed,
      upscale: opts.preview ? 1 : 2,
      output: out.output,
      format: opts.preview ? "jpeg" : out.format,
    },
    blocking,
    warnings,
  };
}

// -- remembering it ----------------------------------------------------------------------------

export const STORAGE_KEY = "inkhand.worksheet";

export interface Saved {
  worksheetId: string;
  layout: Layout;
  output: Output;
}

/** Whatever was stored, if it still looks like a saved worksheet; null otherwise. */
export function loadSaved(raw: string | null): Saved | null {
  try {
    const s = JSON.parse(raw ?? "null") as Saved | null;
    const l = s?.layout;
    const ok = s && typeof s.worksheetId === "string" && /^[0-9a-f]{32}$/.test(s.worksheetId) && l
      && Array.isArray(l.sections) && l.sections.length > 0 && Array.isArray(l.drawn) && Array.isArray(l.pageQuad)
      && Array.isArray(l.frames) && typeof l.nextId === "number" && s.output && typeof s.output.seed === "number";
    return ok ? s : null;
  } catch {
    return null;
  }
}
