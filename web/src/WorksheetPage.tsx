import { useEffect, useState } from "react";
import { ApiError, deleteWorksheet, getWorksheet, uploadWorksheet } from "./api/client";
import type { ApiConfig, Library, Worksheet } from "./api/types";
import { Spinner } from "./components/icons";
import { UploadCard } from "./components/worksheet/UploadCard";
import { WorksheetEditor } from "./components/worksheet/WorksheetEditor";
import { loadSaved, STORAGE_KEY } from "./lib/worksheet";

type State = { kind: "loading" } | { kind: "none" } | { kind: "ready"; ws: Worksheet };

const forget = () => {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // storage disabled
  }
};

/** Worksheet mode: upload a page photo, then write on its printed lines (WorksheetEditor). */
export function WorksheetPage({ library, config }: { library: Library; config: ApiConfig }) {
  // The worksheet you were working on, if this browser remembers one.
  const [saved] = useState(() => loadSaved(localStorage.getItem(STORAGE_KEY)));
  const [state, setState] = useState<State>(saved ? { kind: "loading" } : { kind: "none" });
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  useEffect(() => {
    if (!saved) return;
    const ctrl = new AbortController();
    getWorksheet(saved.worksheetId, ctrl.signal).then(
      (ws) => setState({ kind: "ready", ws }),
      (err: unknown) => {
        if (ctrl.signal.aborted) return;
        forget();                                   // expired or deleted: start fresh
        setState({ kind: "none" });
        if (!(err instanceof ApiError && err.status === 404)) {
          setUploadError("Couldn't reopen the page you were working on.");
        }
      },
    );
    return () => ctrl.abort();
  }, [saved]);

  async function onFile(file: File) {
    setUploading(true);
    setUploadError(null);
    try {
      const ws = await uploadWorksheet(file);
      forget();
      setState({ kind: "ready", ws });
    } catch (err) {
      setUploadError(err instanceof ApiError
        ? (err.status === 0 ? "Can't reach the inkhand API." : err.message) : "The upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function remove(ws: Worksheet) {
    try {
      await deleteWorksheet(ws.worksheet_id);
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 404)) {
        setUploadError(`Couldn't delete it: ${err instanceof ApiError ? err.message : "unknown error"}`);
      }
    }
    forget();
    setState({ kind: "none" });
  }

  if (state.kind === "loading") {
    return <p role="status" className="mt-16 flex items-center justify-center gap-2 text-muted"><Spinner /> Reopening your page…</p>;
  }
  if (state.kind === "none") {
    return <UploadCard maxMb={config.max_upload_mb} ttlDays={config.ttl_days} busy={uploading} error={uploadError}
                       onFile={onFile} />;
  }
  return (
    <WorksheetEditor key={state.ws.worksheet_id} ws={state.ws} library={library}
                     initial={saved?.worksheetId === state.ws.worksheet_id ? saved : null}
                     onStartOver={() => { forget(); setState({ kind: "none" }); }}
                     onRemove={() => void remove(state.ws)} />
  );
}
