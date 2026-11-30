import { useCallback, useEffect, useState } from "react";
import { ApiError, getGlyphs, setVariantEnabled, UNREACHABLE } from "../api/client";
import type { GlyphChar } from "../api/types";

type Load = { status: "loading" } | { status: "ready"; chars: GlyphChar[] } | { status: "error"; error: ApiError };

function asApiError(err: unknown): ApiError {
  return err instanceof ApiError ? err : new ApiError(UNREACHABLE, String(err));
}

function withEnabled(chars: GlyphChar[], ids: Set<string>, enabled: boolean): GlyphChar[] {
  return chars.map((c) => c.variants.some((v) => ids.has(v.id))
    ? { ...c, variants: c.variants.map((v) => (ids.has(v.id) ? { ...v, enabled } : v)) }
    : c);
}

/**
 * Every character of a library with its variants, and switching variants on or off.
 * Switches are optimistic: the grid changes at once and goes back if the API refuses.
 */
export function useGlyphs(libraryId: string, onSaved: () => void) {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    getGlyphs(libraryId, ctrl.signal).then(
      (chars) => setLoad({ status: "ready", chars }),
      (err: unknown) => {
        if (!ctrl.signal.aborted) setLoad({ status: "error", error: asApiError(err) });
      },
    );
    return () => ctrl.abort();
  }, [libraryId]);

  const setEnabled = useCallback(async (variantIds: string[], enabled: boolean) => {
    const ids = new Set(variantIds);
    if (ids.size === 0) return;
    setSaveError(null);
    setSaving((n) => n + 1);
    setLoad((l) => (l.status === "ready" ? { ...l, chars: withEnabled(l.chars, ids, enabled) } : l));
    const results = await Promise.allSettled([...ids].map((id) => setVariantEnabled(libraryId, id, enabled)));
    const failed = new Set([...ids].filter((_, i) => results[i]?.status === "rejected"));
    if (failed.size) {
      setLoad((l) => (l.status === "ready" ? { ...l, chars: withEnabled(l.chars, failed, !enabled) } : l));
      const first = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
      setSaveError(`Couldn't save ${failed.size === 1 ? "that change" : `${failed.size} changes`}: ${
        asApiError(first?.reason).message}`);
    }
    setSaving((n) => n - 1);
    if (failed.size < ids.size) onSaved();
  }, [libraryId, onSaved]);

  return { load, setEnabled, saving: saving > 0, saveError, dismissError: () => setSaveError(null) };
}
