import { useCallback, useEffect, useState } from "react";
import { ApiError, getConfig, getLibrary, UNREACHABLE } from "../api/client";
import type { ApiConfig, Library } from "../api/types";

export type LibraryState =
  | { status: "loading" }
  | { status: "ready"; config: ApiConfig; library: Library }
  | { status: "no-library"; config: ApiConfig }
  | { status: "error"; config: ApiConfig | null; error: ApiError };

/** Load the API config, then the library to write with: `requestedId`, or else the API's demo library. */
export function useLibrary(requestedId: string | null) {
  const [state, setState] = useState<LibraryState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    (async () => {
      let config: ApiConfig | null = null;
      try {
        config = await getConfig(ctrl.signal);
        const id = requestedId ?? config.demo_library;
        if (!id) {
          setState({ status: "no-library", config });
          return;
        }
        setState({ status: "ready", config, library: await getLibrary(id, ctrl.signal) });
      } catch (err) {
        if (ctrl.signal.aborted) return;
        setState({ status: "error", config, error: err instanceof ApiError ? err : new ApiError(UNREACHABLE, String(err)) });
      }
    })();
    return () => ctrl.abort();
  }, [requestedId, attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  /** Fetch again without going back to "loading" (e.g. after switching variants, to update the counts). */
  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  return { state, retry, reload };
}
