import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DEFAULT_STYLE } from "../lib/style";
import { fakeApi } from "../test/fakeApi";
import { useRender } from "./useRender";

const base = { libraryId: "demo", text: "Salut", style: DEFAULT_STYLE, page: 0, delay: 20 };

describe("useRender", () => {
  it("renders once the inputs settle, then reports the page", async () => {
    const { renders } = fakeApi({ renderReply: () => ({ pageCount: 2, missing: "U+0436" }) });
    const { result } = renderHook(() => useRender(base));
    expect(result.current).toMatchObject({ url: null, pending: true });
    await waitFor(() => expect(result.current.pending).toBe(false));
    expect(result.current).toMatchObject({ url: "blob:test/1", pageCount: 2, pageIndex: 0, missing: ["ж"], error: null });
    expect(renders).toHaveLength(1);
    expect(renders[0]).toMatchObject({ text: "Salut", format: "png", style: { dpi: 100 } });
  });

  it("renders at once on load, then collapses a burst of typing into one request", async () => {
    const { renders } = fakeApi();
    const { result, rerender } = renderHook((p) => useRender(p), { initialProps: { ...base, text: "S" } });
    await waitFor(() => expect(result.current.pending).toBe(false));
    for (const text of ["Sa", "Sal", "Salu", "Salut"]) rerender({ ...base, text });
    await waitFor(() => expect(result.current.pending).toBe(false));
    expect(renders.map((r) => r.text)).toEqual(["S", "Salut"]);
  });

  it("keeps the old page on screen while a new one renders, then frees it", async () => {
    fakeApi();
    const { result, rerender } = renderHook((p) => useRender(p), { initialProps: base });
    await waitFor(() => expect(result.current.url).toBe("blob:test/1"));
    rerender({ ...base, text: "Salut lume" });
    expect(result.current).toMatchObject({ url: "blob:test/1", pending: true });
    await waitFor(() => expect(result.current.url).toBe("blob:test/2"));
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test/1");
  });

  it("shows an error only for the inputs that caused it", async () => {
    fakeApi({ renderReply: (req) => (req.text === "bad" ? { status: 422, detail: "nope" } : {}) });
    const { result, rerender } = renderHook((p) => useRender(p), { initialProps: { ...base, text: "bad" } });
    await waitFor(() => expect(result.current.error?.message).toBe("nope"));
    expect(result.current.pending).toBe(false);
    rerender({ ...base, text: "good" });
    expect(result.current.error).toBeNull();
    await waitFor(() => expect(result.current.url).not.toBeNull());
  });

  it("does nothing while paused", async () => {
    const { renders } = fakeApi();
    const { result } = renderHook(() => useRender({ ...base, libraryId: null }));
    await new Promise((r) => setTimeout(r, 60));
    expect(renders).toHaveLength(0);
    expect(result.current.pending).toBe(false);
  });

  it("follows the page the API actually returned", async () => {
    fakeApi({ renderReply: () => ({ pageCount: 2 }) });
    const { result } = renderHook(() => useRender({ ...base, page: 5 }));
    await waitFor(() => expect(result.current.pending).toBe(false));
    expect(result.current.pageIndex).toBe(1);
  });
});
