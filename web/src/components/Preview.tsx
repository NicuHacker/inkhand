import type { PageSize } from "../api/types";
import type { RenderState } from "../hooks/useRender";
import { pageAspect } from "../lib/style";
import { AlertIcon, ChevronLeftIcon, ChevronRightIcon, Spinner } from "./icons";
import { Button } from "./ui";

function describe(chars: string[]): string {
  return chars.map((c) => (c.trim() ? c : `U+${c.codePointAt(0)?.toString(16).toUpperCase().padStart(4, "0")}`))
    .join(" ");
}

export function Preview({ preview, current, page, onPage, paused, className = "" }: {
  preview: RenderState;
  /** The page being shown or on its way (0-based); the counter and arrows follow it. */
  current: number;
  page: PageSize;
  onPage: (page: number) => void;
  /** Rendering is paused (e.g. the text is over the limit): keep the last page, say why elsewhere. */
  paused: boolean;
  className?: string;
}) {
  const { url, pageCount, pageIndex, missing, pending, error } = preview;
  const aspect = pageAspect(page);
  const status = error ? "" : pending ? "Writing…" : paused ? "Paused" : url ? "Up to date" : "";

  return (
    <section aria-label="Preview" className={`lg:sticky lg:top-6 lg:self-start ${className}`}>
      <div className="mx-auto" style={{ width: `min(100%, calc((100dvh - 10rem) * ${aspect}))` }}>
        <div className="relative w-full" style={{ aspectRatio: aspect }}>
          {url ? (
            <img src={url}
                 alt={`Handwritten page ${pageIndex + 1} of ${pageCount}`}
                 className={`absolute inset-0 size-full rounded-[3px] bg-white object-contain
                             shadow-[0_1px_2px_rgba(0,0,0,0.08),0_12px_32px_-8px_rgba(60,40,10,0.28)]
                             transition-opacity duration-200 ${pending ? "opacity-75" : "opacity-100"}`} />
          ) : (
            <div aria-hidden="true"
                 className="absolute inset-0 animate-pulse rounded-[3px] bg-white/80 shadow-[0_12px_32px_-8px_rgba(60,40,10,0.2)]" />
          )}
          {pending && (
            <div className="absolute right-3 top-3 rounded-full bg-panel/90 p-1.5 text-accent shadow-sm">
              <Spinner />
            </div>
          )}
        </div>

        <div className="mt-3 flex min-h-8 items-center justify-between gap-3 text-sm">
          <p aria-live="polite" className="text-muted">{status}</p>
          {pageCount > 1 && (
            <nav aria-label="Pages" className="flex items-center gap-1">
              <Button variant="ghost" aria-label="Previous page" disabled={current === 0}
                      onClick={() => onPage(current - 1)}><ChevronLeftIcon /></Button>
              <span className="tabular-nums text-fg">{current + 1} / {pageCount}</span>
              <Button variant="ghost" aria-label="Next page" disabled={current >= pageCount - 1}
                      onClick={() => onPage(current + 1)}><ChevronRightIcon /></Button>
            </nav>
          )}
        </div>

        {missing.length > 0 && (
          <p role="status" className="mt-2 flex items-start gap-2 rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">
            <AlertIcon className="mt-0.5 shrink-0" />
            <span>
              Your handwriting library has no <span className="font-semibold">{describe(missing)}</span>, so{" "}
              {missing.length === 1 ? "it is" : "they are"} left out.
            </span>
          </p>
        )}
        {error && (
          <p role="alert" className="mt-2 flex items-start gap-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
            <AlertIcon className="mt-0.5 shrink-0" />
            <span>{error.status === 0 ? "Lost the connection to the inkhand API. Is it still running?" : error.message}</span>
          </p>
        )}
      </div>
    </section>
  );
}
