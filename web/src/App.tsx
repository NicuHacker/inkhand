import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { ApiError } from "./api/client";
import type { Library } from "./api/types";
import { StatusScreen } from "./components/StatusScreen";
import { Editor } from "./Editor";
import { useLibrary } from "./hooks/useLibrary";
import { hrefOf, useRoute, type Route } from "./hooks/useRoute";
import { Landing } from "./Landing";
import { LibraryPage } from "./LibraryPage";
import { WorksheetPage } from "./WorksheetPage";

function LibraryBadge({ library }: { library: Library }) {
  return (
    <p className="rounded-full border border-line bg-panel px-3 py-1 text-xs text-muted">
      <span className="font-medium text-fg">{library.is_demo ? "Demo library" : "Your library"}</span>
      {" · "}{library.char_count} characters · {library.enabled_count} glyphs
    </p>
  );
}

function NavLink({ to, current, onNavigate, children }: {
  to: Route;
  current: Route;
  onNavigate: (route: Route) => void;
  children: ReactNode;
}) {
  const active = to === current;
  const onClick = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;   // new tab etc.
    e.preventDefault();
    onNavigate(to);
  };
  return (
    <a href={hrefOf(to)} onClick={onClick} aria-current={active ? "page" : undefined}
       className={`rounded-md px-3 py-1 text-sm transition ${active
         ? "bg-panel text-fg shadow-sm" : "text-muted hover:text-fg"}`}>
      {children}
    </a>
  );
}

export default function App() {
  // ?library=<id> writes with a library built through the API; otherwise the API's demo library.
  const [requested] = useState(() => new URLSearchParams(window.location.search).get("library"));
  const { state, retry, reload } = useLibrary(requested);
  const [route, navigate] = useRoute();

  useEffect(() => {
    document.title = { home: "inkhand · your handwriting, from a few photos", write: "Write · inkhand",
                       library: "Library · inkhand", worksheet: "Worksheet · inkhand" }[route];
  }, [route]);

  return (
    <div className="mx-auto flex min-h-dvh max-w-7xl flex-col px-4 py-5 sm:px-6 lg:px-8">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl leading-none">
            <a href={hrefOf("home")} className="text-accent" aria-current={route === "home" ? "page" : undefined}
               onClick={(e) => {
                 if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
                 e.preventDefault();
                 navigate("home");
               }}>inkhand</a>
          </h1>
          <p className="mt-1.5 text-sm text-muted">Your own handwriting, from a few phone photos.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <nav aria-label="Main" className="flex gap-0.5 rounded-lg border border-line bg-desk/60 p-0.5">
            <NavLink to="write" current={route} onNavigate={navigate}>Write</NavLink>
            <NavLink to="library" current={route} onNavigate={navigate}>Library</NavLink>
            <NavLink to="worksheet" current={route} onNavigate={navigate}>Worksheet</NavLink>
          </nav>
          {state.status === "ready" && route !== "home" && <LibraryBadge library={state.library} />}
        </div>
      </header>

      <main className="flex-1">
        {route === "home" ? <Landing onNavigate={navigate} /> : state.status === "ready" ? (
          state.library.status === "ready" ? (
            route === "library" ? <LibraryPage library={state.library} config={state.config} onChanged={reload} />
              : route === "worksheet" ? <WorksheetPage library={state.library} config={state.config} />
                : <Editor library={state.library} config={state.config} />
          ) : (
            <StatusScreen onRetry={retry} state={{
              status: "error", config: state.config,
              error: new ApiError(409, state.library.status === "building"
                ? "This library is still being built. Try again in a few seconds."
                : `This library could not be built: ${state.library.error ?? "unknown error"}`),
            }} />
          )
        ) : (
          <StatusScreen state={state} onRetry={retry} />
        )}
      </main>

      <footer className="mt-10 border-t border-line pt-4 text-xs text-muted">
        Your text stays in this browser and is sent only to your inkhand API to be written. No fonts, no
        machine learning: every letter is cut from a photo of real handwriting.
      </footer>
    </div>
  );
}
