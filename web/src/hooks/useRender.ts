import { useEffect, useState } from "react";
import { ApiError, render, UNREACHABLE } from "../api/client";
import type { RenderRequest, Style } from "../api/types";
import { PREVIEW_DPI } from "../lib/style";
import { useDebouncedValue } from "./useDebouncedValue";

interface Params {
  /** null pauses rendering (no library yet, or the text is over the limit). */
  libraryId: string | null;
  text: string;
  style: Style;
  page: number;
  dpi?: number;
  delay?: number;
}

export interface RenderState {
  /** Object URL of the page on screen; kept while a newer render is on its way, so nothing flickers. */
  url: string | null;
  pageCount: number;
  pageIndex: number;
  missing: string[];
  /** The inputs changed and the page on screen does not show them yet. */
  pending: boolean;
  /** Error for the current inputs, if their render failed. */
  error: ApiError | null;
}

interface Shown {
  key: string;
  url: string;
  pageCount: number;
  pageIndex: number;
  missing: string[];
}

/**
 * Live preview: renders the page whenever the inputs settle for `delay` ms.
 *
 * Every request is identified by its serialised inputs (`key`). A newer key aborts the request in
 * flight, so a slow, stale answer can never replace a fresher one, and "pending" is simply
 * "the key on screen is not the current key".
 */
export function useRender({ libraryId, text, style, page, dpi = PREVIEW_DPI, delay = 300 }: Params): RenderState {
  const key =
    libraryId === null
      ? null
      : JSON.stringify({ library_id: libraryId, text, style: { ...style, dpi }, format: "png", page } satisfies RenderRequest);
  const settledKey = useDebouncedValue(key, delay);
  const [shown, setShown] = useState<Shown | null>(null);
  const [failure, setFailure] = useState<{ key: string; error: ApiError } | null>(null);

  useEffect(() => {
    if (settledKey === null) return;
    const ctrl = new AbortController();
    render(JSON.parse(settledKey) as RenderRequest, ctrl.signal).then(
      (r) => {
        if (ctrl.signal.aborted) return;
        setShown({ key: settledKey, url: URL.createObjectURL(r.blob), pageCount: r.pageCount, pageIndex: r.pageIndex,
                   missing: r.missing });
        setFailure(null);
      },
      (err: unknown) => {
        if (ctrl.signal.aborted) return;
        setFailure({ key: settledKey, error: err instanceof ApiError ? err : new ApiError(UNREACHABLE, String(err)) });
      },
    );
    return () => ctrl.abort();
  }, [settledKey]);

  // Free each page image once a newer one replaces it (and on unmount).
  useEffect(() => {
    if (!shown) return;
    const url = shown.url;
    return () => URL.revokeObjectURL(url);
  }, [shown]);

  const failedNow = failure !== null && failure.key === key;
  return {
    url: shown?.url ?? null,
    pageCount: shown?.pageCount ?? 1,
    pageIndex: shown?.pageIndex ?? 0,
    missing: shown?.missing ?? [],
    pending: key !== null && shown?.key !== key && !failedNow,
    error: failedNow ? failure.error : null,
  };
}
