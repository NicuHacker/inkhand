import type { ApiConfig, Library, RenderRequest, RenderResult } from "./types";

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

export function getLibrary(id: string, signal?: AbortSignal): Promise<Library> {
  return getJson<Library>(`/api/libraries/${encodeURIComponent(id)}`, signal);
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
