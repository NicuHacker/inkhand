// Mirrors the API's pydantic models (src/inkhand_api/schemas.py). Keep the two in step.

export type Paper = "ruled" | "blank";
export type PageSize = "a4" | "a5" | "letter";
export type ExportFormat = "png" | "jpeg" | "pdf";

/** How the page looks. `dpi` is chosen per request: low for previews, 300 for export. */
export interface Style {
  paper: Paper;
  page: PageSize;
  line_mm: number;
  size: number;
  ink: string;
  bold: number;
  indent: boolean;
  seed: number;
}

export interface RenderRequest {
  library_id: string;
  text: string;
  style: Style & { dpi: number };
  format: ExportFormat;
  page: number;
}

export interface RenderResult {
  blob: Blob;
  pageCount: number;
  /** The page actually returned (the API clamps past-the-end requests to the last page). */
  pageIndex: number;
  /** Characters the library cannot write, decoded from X-Missing-Chars. */
  missing: string[];
}

export interface ApiConfig {
  version: string;
  demo_library: string | null;
  demo_editable: boolean;
  max_upload_mb: number;
  max_text_chars: number;
  ttl_days: number;
  formats: ExportFormat[];
  /** The API serves only its owner, who signs in with a password (owner.py). */
  private: boolean;
  /** Why the server could not fetch its handwriting library (hosted setups), or null. */
  library_problem: string | null;
}

export interface Session {
  /** A password is needed to use this API. */
  required: boolean;
  /** This browser is signed in (always true when no password is needed). */
  owner: boolean;
}

export interface Library {
  id: string;
  status: "building" | "ready" | "failed";
  error: string | null;
  is_demo: boolean;
  char_count: number;
  glyph_count: number;
  enabled_count: number;
  missing: string[];
  source_line_spacing: number | null;
  expires_at: number | null;
  /** How each photo the library was built from was read (guide pages report every line). */
  sheets: SheetReport[];
}

/** POST /api/libraries: one sheet (`sample_id` + `layout_id`) or several (`sheets`, at most 6). */
export type LibraryCreate =
  | { sample_id: string; layout_id: string }
  | { sheets: { sample_id: string; layout_id: string }[] };

/** GET /api/guide: what to write on each page, so a photo can be read without a layout file. */
export interface Guide {
  /** Each character is written this many times. */
  variants: number;
  /** `layout_id` is "guide-<page>"; each string in `lines` is one ruled line. */
  pages: { page: number; layout_id: string; lines: string[] }[];
}

export type LineStatus = "ok" | "unsure" | "unclear" | "missing";

export interface SheetReport {
  sample_id: string;
  layout_id: string;
  lines: {
    chars: string;
    status: LineStatus;
    /** x0, y0, x1, y1 in the pixels of the uploaded photo. */
    box: [number, number, number, number] | null;
    groups: { char: string; box: [number, number, number, number]; variants: number }[];
  }[];
  warnings: string[];
}

/** One stored variant of a character, as GET /api/libraries/{id}/glyphs lists it. */
export interface Variant {
  id: string;
  /** API path of the glyph PNG (an alpha mask; add ?ink=rrggbb for coloured ink on transparent). */
  url: string;
  /** px from the top of the PNG to the baseline. */
  baseline: number;
  /** Line spacing of the source sheet, px: all glyph metrics are relative to it. */
  sp: number;
  width: number;
  height: number;
  enabled: boolean;
}

export interface GlyphChar {
  char: string;
  codepoint: string;
  variants: Variant[];
}

// -- worksheets -------------------------------------------------------------------------------

/** A point in the worksheet photo's own pixels. */
export type Point = [number, number];

/** A printed answer line the API found on the photo: y = k[0] * x + k[1], from x0 to x1. */
export interface PrintedLine {
  index: number;
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  k: [number, number];
}

export interface Worksheet {
  worksheet_id: string;
  width: number;
  height: number;
  lines: PrintedLine[];
  /** Corners of a sheet of paper found in the photo (TL, TR, BR, BL), if any. */
  sheet: Point[] | null;
  expires_at: number | null;
}

export interface UploadedPicture {
  picture_id: string;
  width: number;
  height: number;
}

export interface LineIn {
  x0: number;
  x1: number;
  k: [number, number];
}

export interface FillSection {
  lines: number[];
  line_list: LineIn[];
  text: string[];
  indent: boolean;
  spacing_scale: number;
}

export interface FillFrame {
  picture_id: string;
  quad: Point[];
  inset: number;
}

export type FillOutput = "photo" | "scan" | "a4";
export type FillFormat = "jpeg" | "png" | "pdf";

export interface FillRequest {
  library_id: string;
  sections: FillSection[];
  frames: FillFrame[];
  page_quad: Point[] | null;
  ink: string;
  seed: number;
  upscale: number;
  output: FillOutput;
  format: FillFormat;
}

/** Text written across a photographed blank sheet, in the Write page's style (`WriteIn` in schemas.py). */
export interface WriteRequest {
  library_id: string;
  text: string;
  style: Style;
  /** null: the corners found on upload, else the whole photo. */
  page_quad: Point[] | null;
  format: FillFormat;
}
