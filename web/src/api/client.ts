import type {
  ApiConfig, Session, FillRequest, GlyphChar, Library, RenderRequest, RenderResult, UploadedPicture, Variant, Worksheet,
  WriteRequest,
} from "./types";

/** Empty in development (Vite proxies /api); the deployed API's origin in production. */
const BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Status 0 means the request never got an answer (API not running, network down). */
export const UNREACHABLE = 0;

async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(UNREACHABLE, "Can't reach the inkhand API.");
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

async function errorFrom(res: Response): Promise<ApiError> {
  let message = `${res.status} ${res.statusText}`.trim();
  try {
    const body: unknown = await res.json();
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string") message = detail;
    else if (Array.isArray(detail)) {
      message = detail.map((d) => (d as { msg?: string }).msg ?? "").filter(Boolean).join("; ") || message;
    }
  } catch {
    // not JSON: keep the status line
  }
  return new ApiError(res.status, message);
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await request(path, { signal })).json() as Promise<T>;
}

export function getConfig(signal?: AbortSignal): Promise<ApiConfig> {
  return getJson<ApiConfig>("/api/config", signal);
}

export function getSession(signal?: AbortSignal): Promise<Session> {
  return getJson<Session>("/api/session", signal);
}

/** Sign in to an owner-only API. The API answers with an HttpOnly cookie that later requests carry. */
export async function signIn(password: string): Promise<void> {
  await request("/api/session", { method: "POST", headers: { "Content-Type": "application/json" },
                                  body: JSON.stringify({ password }) });
}

export async function signOut(): Promise<void> {
  await request("/api/session", { method: "DELETE" });
}

export function getLibrary(id: string, signal?: AbortSignal): Promise<Library> {
  return getJson<Library>(`/api/libraries/${encodeURIComponent(id)}`, signal);
}

export function getGlyphs(libraryId: string, signal?: AbortSignal): Promise<GlyphChar[]> {
  return getJson<GlyphChar[]>(`/api/libraries/${encodeURIComponent(libraryId)}/glyphs`, signal);
}

export async function setVariantEnabled(libraryId: string, variantId: string, enabled: boolean): Promise<Variant> {
  const res = await request(
    `/api/libraries/${encodeURIComponent(libraryId)}/glyphs/${encodeURIComponent(variantId)}`,
    { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }) },
  );
  return res.json() as Promise<Variant>;
}

/** Full URL of a variant's PNG drawn in `ink` (#rrggbb) on a transparent background. */
export function glyphImageUrl(variant: Variant, ink: string): string {
  return `${BASE}${variant.url}?ink=${ink.replace("#", "")}`;
}

export async function render(req: RenderRequest, signal?: AbortSignal): Promise<RenderResult> {
  const res = await request("/api/render", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  return {
    blob: await res.blob(),
    pageCount: Number(res.headers.get("X-Page-Count") ?? "1"),
    pageIndex: Number(res.headers.get("X-Page-Index") ?? "0"),
    missing: parseMissing(res.headers.get("X-Missing-Chars")),
  };
}

/** "U+0436,U+2713" -> ["ж", "✓"]. Anything malformed is ignored. */
export function parseMissing(header: string | null): string[] {
  if (!header) return [];
  return header
    .split(",")
    .map((s) => s.trim())
    .filter((s) => /^U\+[0-9A-F]{4,6}$/i.test(s))
    .map((s) => String.fromCodePoint(parseInt(s.slice(2), 16)));
}

// -- worksheets -------------------------------------------------------------------------------

async function upload<T>(path: string, file: File, signal?: AbortSignal): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  return (await request(path, { method: "POST", body: form, signal })).json() as Promise<T>;
}

const ws = (id: string) => `/api/worksheets/${encodeURIComponent(id)}`;

export function uploadWorksheet(file: File, signal?: AbortSignal): Promise<Worksheet> {
  return upload<Worksheet>("/api/worksheets", file, signal);
}

export function getWorksheet(id: string, signal?: AbortSignal): Promise<Worksheet> {
  return getJson<Worksheet>(ws(id), signal);
}

/** The stored photo, scaled down for display; overlay coordinates stay in full-size pixels. */
export function worksheetPhotoUrl(id: string, maxWidth = 1600): string {
  return `${BASE}${ws(id)}/photo?max_width=${maxWidth}`;
}

export function uploadPicture(worksheetId: string, file: File): Promise<UploadedPicture> {
  return upload<UploadedPicture>(`${ws(worksheetId)}/pictures`, file);
}

export async function fillWorksheet(worksheetId: string, req: FillRequest, signal?: AbortSignal):
  Promise<{ blob: Blob; log: string }> {
  const res = await request(`${ws(worksheetId)}/fill`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  return { blob: await res.blob(), log: res.headers.get("X-Fill-Log") ?? "" };
}

/** Write text across the sheet of paper in a worksheet photo. */
export async function writeOnPaper(worksheetId: string, req: WriteRequest, signal?: AbortSignal):
  Promise<{ blob: Blob; missing: string[] }> {
  const res = await request(`${ws(worksheetId)}/write`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });
  return { blob: await res.blob(), missing: parseMissing(res.headers.get("X-Missing-Chars")) };
}

export async function deleteWorksheet(id: string): Promise<void> {
  await request(ws(id), { method: "DELETE" });
}
