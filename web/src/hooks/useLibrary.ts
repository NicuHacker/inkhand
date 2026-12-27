import { useCallback, useEffect, useState } from "react";
import { ApiError, getConfig, getLibrary, getSession, UNREACHABLE } from "../api/client";
import type { ApiConfig, Library } from "../api/types";

export type LibraryState =
  | { status: "loading" }
  | { status: "waking" }
  | { status: "locked"; config: ApiConfig }
  | { status: "ready"; config: ApiConfig; library: Library }
  | { status: "no-library"; config: ApiConfig }
  | { status: "error"; config: ApiConfig | null; error: ApiError };

/**
 * What a proxy answers while a free server that went to sleep starts up again. The API is asked again
 * after each delay (about 75 seconds in all) before the page gives up.
 */
const WAKING = new Set([502, 503, 504]);
export const WAKE_DELAYS_MS = [500, 1000, 2000, 4000, 8000, 10_000, 10_000, 10_000, 10_000, 10_000, 10_000];

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => { clearTimeout(timer); resolve(); }, { once: true });
  });
}

/**
 * Load the API config, then the library to write with: `requestedId`, or else the API's demo library.
 * A private API that this browser is not signed in to gives "locked" instead, without asking for the library.
 */
export function useLibrary(requestedId: string | null) {
  const [state, setState] = useState<LibraryState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    (async () => {
      let config: ApiConfig | null = null;
      for (let tries = 0; ; tries++) {
        try {
          config = await getConfig(ctrl.signal);
          if (config.private && !(await getSession(ctrl.signal)).owner) {
            setState({ status: "locked", config });
            return;
          }
          const id = requestedId ?? config.demo_library;
          if (!id) {
            setState({ status: "no-library", config });
            return;
          }
          setState({ status: "ready", config, library: await getLibrary(id, ctrl.signal) });
          return;
        } catch (err) {
          if (ctrl.signal.aborted) return;
          const error = err instanceof ApiError ? err : new ApiError(UNREACHABLE, String(err));
          if (WAKING.has(error.status) && tries < WAKE_DELAYS_MS.length) {
            setState({ status: "waking" });
            await sleep(WAKE_DELAYS_MS[tries]!, ctrl.signal);
            if (ctrl.signal.aborted) return;
            continue;
          }
          setState(error.status === 401 && config ? { status: "locked", config } : { status: "error", config, error });
          return;
        }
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
