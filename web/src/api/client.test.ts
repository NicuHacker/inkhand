import { describe, expect, it, vi } from "vitest";
import { fakeApi, unreachableApi } from "../test/fakeApi";
import { ApiError, getLibrary, parseMissing, render, UNREACHABLE } from "./client";
import type { RenderRequest } from "./types";

const REQ: RenderRequest = {
  library_id: "demo", text: "Salut", format: "png", page: 0,
  style: { paper: "ruled", page: "a4", line_mm: 8, size: 1.12, ink: "#222a78", bold: 1, indent: true, seed: 1, dpi: 100 },
};

describe("parseMissing", () => {
  it("decodes code points and ignores junk", () => {
    expect(parseMissing("U+0436,U+2713")).toEqual(["ж", "✓"]);
    expect(parseMissing("U+1F600")).toEqual(["😀"]);
    expect(parseMissing("")).toEqual([]);
    expect(parseMissing(null)).toEqual([]);
    expect(parseMissing("nonsense, U+00E9 ,<script>")).toEqual(["é"]);
  });
});

describe("render", () => {
  it("posts the request and reads the page headers", async () => {
    const { fetchMock, renders } = fakeApi({ renderReply: () => ({ pageCount: 3, pageIndex: 2, missing: "U+0436" }) });
    const r = await render({ ...REQ, page: 7 });
    expect(renders).toEqual([{ ...REQ, page: 7 }]);
    expect(fetchMock.mock.calls[0]?.[1]?.method).toBe("POST");
    expect(r).toMatchObject({ pageCount: 3, pageIndex: 2, missing: ["ж"] });
    expect(await r.blob.text()).toBe("fake png");
  });

  it("turns the API's error detail into the message", async () => {
    fakeApi({ renderReply: () => ({ status: 413, detail: "The text is longer than 2000 characters." }) });
    await expect(render(REQ)).rejects.toEqual(new ApiError(413, "The text is longer than 2000 characters."));
  });

  it("joins validation errors", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(
      JSON.stringify({ detail: [{ msg: "dpi too high" }, { msg: "ink is not a colour" }] }), { status: 422 })));
    await expect(render(REQ)).rejects.toThrow("dpi too high; ink is not a colour");
  });

  it("reports an unreachable API as status 0", async () => {
    unreachableApi();
    await expect(getLibrary("demo")).rejects.toMatchObject({ status: UNREACHABLE });
  });

  it("lets aborts through untouched", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new DOMException("aborted", "AbortError");
    }));
    await expect(render(REQ)).rejects.toMatchObject({ name: "AbortError" });
  });
});
