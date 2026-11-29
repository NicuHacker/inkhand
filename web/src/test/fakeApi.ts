import { vi } from "vitest";
import type { ApiConfig, Library, RenderRequest } from "../api/types";

export const CONFIG: ApiConfig = {
  version: "0.1.0", demo_library: "demo", demo_editable: true, max_upload_mb: 15, max_text_chars: 2000,
  ttl_days: 7, formats: ["png", "jpeg", "pdf"],
};

export const LIBRARY: Library = {
  id: "demo", status: "ready", error: null, is_demo: true, char_count: 90, glyph_count: 275, enabled_count: 275,
  missing: [], source_line_spacing: 74, expires_at: null,
};

export interface RenderReply {
  pageCount?: number;
  pageIndex?: number;
  missing?: string;
  status?: number;
  detail?: string;
}

/**
 * A stand-in for the inkhand API behind `fetch`. Records every render request; `renderReply` decides
 * the answer (by default one page, echoing the requested page).
 */
export function fakeApi(opts: {
  config?: Partial<ApiConfig> | null;
  library?: Partial<Library> | null;
  renderReply?: (req: RenderRequest) => RenderReply;
} = {}) {
  const renders: RenderRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const json = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

    if (url.endsWith("/api/config")) {
      return opts.config === null ? json({ detail: "boom" }, 500) : json({ ...CONFIG, ...opts.config });
    }
    if (url.includes("/api/libraries/")) {
      return opts.library === null ? json({ detail: "Not found (unknown or expired id)." }, 404)
        : json({ ...LIBRARY, ...opts.library });
    }
    if (url.endsWith("/api/render")) {
      const req = JSON.parse(String(init?.body)) as RenderRequest;
      renders.push(req);
      const r = opts.renderReply?.(req) ?? {};
      if (r.status && r.status >= 400) return json({ detail: r.detail ?? "error" }, r.status);
      const type = { png: "image/png", jpeg: "image/jpeg", pdf: "application/pdf" }[req.format];
      // A string body: jsdom's Blob is not one Node's Response understands.
      return new Response(`fake ${req.format}`, {
        status: 200,
        headers: {
          "Content-Type": type,
          "X-Page-Count": String(r.pageCount ?? 1),
          "X-Page-Index": String(r.pageIndex ?? Math.min(req.page, (r.pageCount ?? 1) - 1)),
          "X-Missing-Chars": r.missing ?? "",
        },
      });
    }
    return json({ detail: "no such route" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, renders };
}

/** Make every fetch fail the way it does when the API isn't running. */
export function unreachableApi() {
  const fetchMock = vi.fn(async () => {
    throw new TypeError("Failed to fetch");
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
