import type { ReactNode } from "react";
import type { LibraryState } from "../hooks/useLibrary";
import { Spinner } from "./icons";
import { Button } from "./ui";

const START_API = "python -m inkhand_api.main --demo-lib data/lib --demo-editable";

function Card({ title, children, onRetry }: { title: string; children: ReactNode; onRetry?: () => void }) {
  return (
    <div className="mx-auto mt-10 max-w-xl rounded-2xl bg-panel p-7 shadow-sm">
      <h2 className="text-[21px] font-semibold tracking-[0.011em] text-fg">{title}</h2>
      <div className="mt-3 space-y-3 text-sm leading-relaxed text-muted">{children}</div>
      {onRetry && <Button variant="primary" className="mt-5" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

function Command({ children }: { children: string }) {
  return <pre className="overflow-x-auto rounded-lg bg-fill px-3 py-2 font-mono text-xs text-fg">{children}</pre>;
}

/** Everything that can stand between the user and the editor: loading, no API, no library. */
export function StatusScreen({ state, onRetry }: {
  state: Exclude<LibraryState, { status: "ready" | "locked" }>;
  onRetry: () => void;
}) {
  if (state.status === "waking") {
    return (
      <div role="status" className="mt-16 text-center">
        <p className="flex items-center justify-center gap-2 text-fg"><Spinner /> Waking inkhand up…</p>
        <p className="mt-2 text-sm text-muted">It sleeps when nobody uses it. This takes up to a minute.</p>
      </div>
    );
  }
  if (state.status === "loading") {
    return (
      <p role="status" className="mt-16 flex items-center justify-center gap-2 text-muted">
        <Spinner /> Connecting to the inkhand API…
      </p>
    );
  }
  if (state.status === "no-library" && state.config.private) {
    return (
      <Card title="The handwriting library didn't load" onRetry={onRetry}>
        <p>The server is running, but it couldn't fetch the library it writes with
          {state.config.library_problem ? <>: <span className="text-fg">{state.config.library_problem}</span>.</> : "."}</p>
        <p>Fix the setting in the API service's environment on Render. The server tries again every five
          minutes, and at once after a redeploy.</p>
      </Card>
    );
  }
  if (state.status === "no-library") {
    return (
      <Card title="No handwriting library yet" onRetry={onRetry}>
        <p>The API is running, but it has no library to write with. Start it with your own library as the demo:</p>
        <Command>{START_API}</Command>
      </Card>
    );
  }
  if (state.error.status === 0) {
    return (
      <Card title="The inkhand API isn't running" onRetry={onRetry}>
        <p>This page writes through the inkhand API on your computer. Start it from the project folder:</p>
        <Command>{START_API}</Command>
        <p>Then try again. The page talks to it at <code className="text-fg">/api</code> (port 8000).</p>
      </Card>
    );
  }
  if (state.error.status === 404) {
    return (
      <Card title="That library isn't here" onRetry={onRetry}>
        <p>It may have expired (libraries are kept for {state.config?.ttl_days ?? 7} days) or the link is wrong.</p>
      </Card>
    );
  }
  return (
    <Card title="Something went wrong" onRetry={onRetry}>
      <p>{state.error.message}</p>
    </Card>
  );
}
