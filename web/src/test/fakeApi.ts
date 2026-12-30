import { vi } from "vitest";
import type { ApiConfig, FillRequest, GlyphChar, Library, RenderRequest, Worksheet, WriteRequest } from "../api/types";

export const CONFIG: ApiConfig = {
  version: "0.1.0", demo_library: "demo", demo_editable: true, max_upload_mb: 15, max_text_chars: 2000,
  ttl_days: 7, formats: ["png", "jpeg", "pdf"], private: false,
  library_problem: null,
};

/** The password the fake API accepts when it is private. */
export const PASSWORD = "the owner's password";

export const LIBRARY: Library = {
  id: "demo", status: "ready", error: null, is_demo: true, char_count: 90, glyph_count: 275, enabled_count: 275,
  missing: [], source_line_spacing: 74, expires_at: null, sheets: [],
};

function variants(char: string, n: number): GlyphChar {
  const code = char.codePointAt(0)!.toString(16).padStart(4, "0");
  return {
    char,
    codepoint: `U+${code.toUpperCase()}`,
    variants: Array.from({ length: n }, (_, i) => ({
      id: `u${code}_${i}`, url: `/api/libraries/demo/glyphs/u${code}_${i}.png`,
      baseline: 40, sp: 74, width: 30 + i, height: 42, enabled: true,
    })),
  };
}

/** A small library: letters (with Romanian ones), a digit and punctuation. */
export const GLYPHS: GlyphChar[] = [variants("a", 3), variants("ă", 3), variants("B", 2), variants("1", 3),
  variants("!", 3), variants(",", 2)];

/** A 900 x 600 worksheet photo with three printed lines, like the API's own test image. */
export const WORKSHEET: Worksheet = {
  worksheet_id: "e".repeat(32), width: 900, height: 600, expires_at: 1_900_000_000, sheet: null,
  lines: [150, 230, 310].map((y, index) => ({ index, x0: 60, x1: 840, y0: y, y1: y + 3, k: [3 / 780, y - (3 / 780) * 60] })),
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
  glyphs?: GlyphChar[];
  /** Decide a PATCH's answer: return a status >= 400 to refuse it. */
  patchReply?: (variantId: string, enabled: boolean) => { status?: number; detail?: string };
  /** null: the API has no such worksheet (expired or deleted). */
  worksheet?: Worksheet | null;
  fillReply?: (req: FillRequest) => { status?: number; detail?: string; log?: string };
  writeReply?: (req: WriteRequest) => { status?: number; detail?: string };
  /** A private API: true = this browser is not signed in yet, false = it is. */
  locked?: boolean;
  /** Answer the first requests with this status, as a proxy does while a sleeping server wakes up. */
  waking?: { times: number; status: number };
} = {}) {
  const renders: RenderRequest[] = [];
  const patches: { id: string; enabled: boolean }[] = [];
  const fills: FillRequest[] = [];
  const writes: WriteRequest[] = [];
  const worksheetCalls: { method: string; path: string }[] = [];
  let worksheet: Worksheet | null = opts.worksheet === undefined ? WORKSHEET : opts.worksheet;
  let pictures = 0;
  const glyphs: GlyphChar[] = structuredClone(opts.glyphs ?? GLYPHS);
  const signIns: string[] = [];
  let signedIn = !opts.locked;
  let waking = opts.waking?.times ?? 0;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const json = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

    if (waking > 0) {
      waking -= 1;
      return new Response("Gateway Timeout", { status: opts.waking!.status });
    }
    if (url.endsWith("/api/session")) {
      if (method === "POST") {
        const { password } = JSON.parse(String(init?.body)) as { password: string };
        signIns.push(password);
        if (password !== PASSWORD) return json({ detail: "That password is not right." }, 401);
        signedIn = true;
      } else if (method === "DELETE") {
        signedIn = opts.locked === undefined;
      } else {
        return json({ required: opts.locked !== undefined, owner: signedIn });
      }
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/api/config")) {
      return opts.config === null ? json({ detail: "boom" }, 500)
        : json({ ...CONFIG, private: opts.locked !== undefined, ...opts.config });
    }
    if (!signedIn) return json({ detail: "inkhand is private: sign in to use it." }, 401);

    const wsMatch = url.match(/\/api\/worksheets(?:\/([0-9a-f]+))?(?:\/(pictures|fill|write))?$/);
    if (wsMatch) {
      const [, id, sub] = wsMatch;
      worksheetCalls.push({ method, path: url });
      if (!id && method === "POST") {
        worksheet = opts.worksheet ?? WORKSHEET;
        return json(worksheet, 201);
      }
      if (!worksheet || id !== worksheet.worksheet_id) return json({ detail: "Not found (unknown or expired id)." }, 404);
      if (sub === "pictures") return json({ picture_id: `${++pictures}`.padStart(32, "a"), width: 160, height: 100 }, 201);
      if (sub === "fill") {
        const req = JSON.parse(String(init?.body)) as FillRequest;
        fills.push(req);
        const r = opts.fillReply?.(req) ?? {};
        if (r.status && r.status >= 400) return json({ detail: r.detail ?? "error" }, r.status);
        const type = { jpeg: "image/jpeg", png: "image/png", pdf: "application/pdf" }[req.format];
        return new Response(`fake ${req.format}`, { status: 200, headers: { "Content-Type": type,
          "X-Fill-Log": r.log ?? req.sections.map((s) => `page: ${s.lines.length + s.line_list.length} lines, size 0.85, 0 left empty`).join(" | ") } });
      }
      if (sub === "write") {
        const req = JSON.parse(String(init?.body)) as WriteRequest;
        writes.push(req);
        const r = opts.writeReply?.(req) ?? {};
        if (r.status && r.status >= 400) return json({ detail: r.detail ?? "error" }, r.status);
        return new Response(`fake ${req.format}`, { status: 200, headers: { "Content-Type": "image/jpeg",
          "X-Missing-Chars": "" } });
      }
      if (method === "DELETE") {
        worksheet = null;
        return new Response(null, { status: 204 });
      }
      return json(worksheet);
    }
    const patch = url.match(/\/api\/libraries\/[^/]+\/glyphs\/([^/?]+)$/);
    if (patch && init?.method === "PATCH") {
      const id = decodeURIComponent(patch[1]!);
      const { enabled } = JSON.parse(String(init.body)) as { enabled: boolean };
      patches.push({ id, enabled });
      const r = opts.patchReply?.(id, enabled) ?? {};
      if (r.status && r.status >= 400) return json({ detail: r.detail ?? "error" }, r.status);
      const v = glyphs.flatMap((c) => c.variants).find((x) => x.id === id);
      if (!v) return json({ detail: `Unknown glyph variant: ${id}` }, 404);
      v.enabled = enabled;
      return json(v);
    }
    if (/\/api\/libraries\/[^/]+\/glyphs$/.test(url)) return json(glyphs);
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
  return { fetchMock, renders, patches, fills, writes, worksheetCalls, signIns };
}

/** Make every fetch fail the way it does when the API isn't running. */
export function unreachableApi() {
  const fetchMock = vi.fn(async () => {
    throw new TypeError("Failed to fetch");
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
