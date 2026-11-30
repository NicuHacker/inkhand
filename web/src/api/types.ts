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
