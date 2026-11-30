import type { PageSize, Paper, Style } from "../api/types";

export const DEFAULT_STYLE: Style = {
  paper: "ruled",
  page: "a4",
  line_mm: 8,
  size: 1.12,
  ink: "#222a78",
  bold: 1,
  indent: true,
  seed: 1,
};

export const INKS = [
  { name: "Ballpoint blue", value: "#222a78" },
  { name: "Black", value: "#1f1f24" },
  { name: "Red", value: "#a3262a" },
  { name: "Green", value: "#1f5c3a" },
  { name: "Violet", value: "#4a2a7a" },
] as const;

/** Slider ranges: [min, max, step]. Within the API's limits (schemas.StyleIn). */
export const RANGES = {
  line_mm: [5, 16, 0.5],
  size: [0.6, 1.8, 0.02],
  bold: [0, 3, 1],
} as const satisfies Record<string, readonly [number, number, number]>;

export const PAPERS: { value: Paper; label: string }[] = [
  { value: "ruled", label: "Ruled" },
  { value: "blank", label: "Blank" },
];

export const PAGE_SIZES: { value: PageSize; label: string; mm: [number, number] }[] = [
  { value: "a4", label: "A4", mm: [210, 297] },
  { value: "a5", label: "A5", mm: [148, 210] },
  { value: "letter", label: "Letter", mm: [215.9, 279.4] },
];

export const PREVIEW_DPI = 100;
export const EXPORT_DPI = 300;
export const MAX_SEED = 2 ** 31 - 1;

export const SAMPLE_TEXT = `Dragă jurnalule,

Astăzi am învățat să-mi transform scrisul de mână în pagini noi. Fiecare literă e decupată dintr-o fotografie a scrisului meu, așa că nicio pagină nu arată la fel de două ori.

The quick brown fox jumps over the lazy dog. 0123456789`;

export function pageAspect(page: PageSize): number {
  const [w, h] = PAGE_SIZES.find((p) => p.value === page)?.mm ?? [210, 297];
  return w / h;
}

export function randomSeed(): number {
  const buf = new Uint32Array(1);
  crypto.getRandomValues(buf);
  return (buf[0] ?? 1) % MAX_SEED;
}

function clamp(n: unknown, [min, max]: readonly [number, number, number], fallback: number): number {
  return typeof n === "number" && Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback;
}

/** Turn anything (e.g. an old or hand-edited localStorage entry) into a valid Style. */
export function sanitizeStyle(raw: unknown): Style {
  const s = (raw && typeof raw === "object" ? raw : {}) as Partial<Record<keyof Style, unknown>>;
  const d = DEFAULT_STYLE;
  return {
    paper: PAPERS.some((p) => p.value === s.paper) ? (s.paper as Paper) : d.paper,
    page: PAGE_SIZES.some((p) => p.value === s.page) ? (s.page as PageSize) : d.page,
    line_mm: clamp(s.line_mm, RANGES.line_mm, d.line_mm),
    size: clamp(s.size, RANGES.size, d.size),
    ink: typeof s.ink === "string" && /^#[0-9a-f]{6}$/i.test(s.ink) ? s.ink.toLowerCase() : d.ink,
    bold: Math.round(clamp(s.bold, RANGES.bold, d.bold)),
    indent: typeof s.indent === "boolean" ? s.indent : d.indent,
    seed: Math.round(clamp(s.seed, [0, MAX_SEED, 1], d.seed)),
  };
}

/** The ink colour chosen in the editor (remembered in localStorage), for showing glyphs in it elsewhere. */
export function storedInk(): string {
  try {
    return sanitizeStyle(JSON.parse(localStorage.getItem("inkhand.style") ?? "null")).ink;
  } catch {
    return DEFAULT_STYLE.ink;
  }
}
