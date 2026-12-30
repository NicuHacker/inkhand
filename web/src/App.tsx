import { useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { ApiError, signOut } from "./api/client";
import type { Library } from "./api/types";
import { PrivateScreen } from "./components/PrivateScreen";
import { StatusScreen } from "./components/StatusScreen";
import { Button } from "./components/ui";
import { Editor } from "./Editor";
import { useLibrary } from "./hooks/useLibrary";
import { hrefOf, useRoute, type Route } from "./hooks/useRoute";
import { Landing } from "./Landing";
import { LibraryPage } from "./LibraryPage";
import { WorksheetPage } from "./WorksheetPage";

function LibraryBadge({ library }: { library: Library }) {
  return (
    <p className="hidden text-xs text-muted lg:block">
      <span className="text-fg">{library.is_demo ? "Demo library" : "Your library"}</span>
      {" · "}{library.char_count} characters · {library.enabled_count} glyphs
    </p>
  );
}

/** A plain left click, not one that opens a new tab or window. */
const plainClick = (e: MouseEvent<HTMLAnchorElement>) =>
  !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0);

function NavLink({ to, current, onNavigate, children }: {
  to: Route;
  current: Route;
  onNavigate: (route: Route) => void;
  children: ReactNode;
}) {
  const active = to === current;
  return (
    <a href={hrefOf(to)} aria-current={active ? "page" : undefined}
       onClick={(e) => { if (plainClick(e)) { e.preventDefault(); onNavigate(to); } }}
       className={`rounded-full px-3 py-1.5 text-sm transition-colors duration-150 ${active
         ? "bg-fill font-medium text-fg" : "text-muted hover:text-fg"}`}>
      {children}
    </a>
  );
}

export default function App() {
  // ?library=<id> writes with a library built through the API; otherwise the API's demo library.
  const [requested] = useState(() => new URLSearchParams(window.location.search).get("library"));
  const { state, retry, reload } = useLibrary(requested);
  const [route, navigate] = useRoute();
  const signedIn = state.status === "ready" && state.config.private;
  const leave = () => { void signOut().finally(retry); };

  useEffect(() => {
    document.title = { home: "inkhand · your handwriting, from a few photos", write: "Write · inkhand",
                       library: "Library · inkhand", worksheet: "Worksheet · inkhand" }[route];
  }, [route]);

  const app = route === "home" ? null
    : state.status === "locked" ? <PrivateScreen route={route} onSignedIn={retry} />
    : state.status !== "ready" ? <StatusScreen state={state} onRetry={retry} />
    : state.library.status !== "ready" ? (
      <StatusScreen onRetry={retry} state={{
        status: "error", config: state.config,
        error: new ApiError(409, state.library.status === "building"
          ? "This library is still being built. Try again in a few seconds."
          : `This library could not be built: ${state.library.error ?? "unknown error"}`),
      }} />
    ) : route === "library" ? <LibraryPage library={state.library} config={state.config} onChanged={reload} />
      : route === "worksheet" ? <WorksheetPage library={state.library} config={state.config} />
        : <Editor library={state.library} config={state.config} />;

  return (
    <div className="flex min-h-dvh flex-col">
      {/* The controls float on a thin translucent bar that the content scrolls under. */}
      <header className="glass-bar sticky top-0 z-50 border-b border-line/60">
        <div className="mx-auto flex h-13 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <a href={hrefOf("home")} aria-current={route === "home" ? "page" : undefined}
             className="text-[19px] font-semibold tracking-[-0.02em] text-fg"
             onClick={(e) => { if (plainClick(e)) { e.preventDefault(); navigate("home"); } }}>inkhand</a>
          <div className="flex items-center gap-4">
            {state.status === "ready" && route !== "home" && <LibraryBadge library={state.library} />}
            <nav aria-label="Main" className="flex gap-0.5">
              <NavLink to="write" current={route} onNavigate={navigate}>Write</NavLink>
              <NavLink to="library" current={route} onNavigate={navigate}>Library</NavLink>
              <NavLink to="worksheet" current={route} onNavigate={navigate}>Worksheet</NavLink>
            </nav>
            {signedIn && (   // on phones the bar is full: Sign Out moves to the footer
              <span className="hidden sm:block">
                <Button variant="ghost" className="whitespace-nowrap" onClick={leave}>Sign Out</Button>
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1">
        {route === "home" ? <Landing onNavigate={navigate} />
          : <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{app}</div>}
      </main>

      <footer className="border-t border-line/60">
        <p className="mx-auto max-w-7xl px-4 py-5 text-xs leading-relaxed text-muted sm:px-6 lg:px-8">
          What you type stays in this browser and goes only to inkhand's own server to be written. No font and no
          machine learning in the handwriting: every letter is cut from a photo of real handwriting.
        </p>
        {signedIn && (
          <div className="mx-auto max-w-7xl px-4 pb-5 sm:hidden">
            <Button variant="ghost" className="-ml-4" onClick={leave}>Sign Out</Button>
          </div>
        )}
      </footer>
    </div>
  );
}
