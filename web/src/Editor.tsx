import { useState } from "react";
import type { ApiConfig, Library, Style } from "./api/types";
import { ExportPanel } from "./components/ExportPanel";
import { Preview } from "./components/Preview";
import { StyleControls } from "./components/StyleControls";
import { TextPanel } from "./components/TextPanel";
import { useRender } from "./hooks/useRender";
import { useStoredState } from "./hooks/useStoredState";
import { DEFAULT_STYLE, SAMPLE_TEXT, sanitizeStyle } from "./lib/style";

const asText = (raw: unknown) => (typeof raw === "string" ? raw : SAMPLE_TEXT);

/** Type on the left, watch it appear in your handwriting on the right. */
export function Editor({ library, config }: { library: Library; config: ApiConfig }) {
  const [text, setText] = useStoredState("inkhand.text", SAMPLE_TEXT, asText);
  const [style, setStyle] = useStoredState<Style>("inkhand.style", DEFAULT_STYLE, sanitizeStyle);
  const [page, setPage] = useState(0);

  const tooLong = text.length > config.max_text_chars;
  const preview = useRender({ libraryId: tooLong ? null : library.id, text, style, page });
  // While a page is on its way, count from the page asked for, so quick clicks add up instead of
  // all counting from the page still on screen. Otherwise trust the page the API returned.
  const current = preview.pending ? Math.min(page, preview.pageCount - 1) : preview.pageIndex;
  const goTo = (p: number) => setPage(Math.max(0, Math.min(p, preview.pageCount - 1)));

  // One grid, in reading order for small screens (text, preview, look, export). On wide screens the
  // panels form the left column and the preview spans all their rows on the right.
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(340px,420px)_1fr] lg:gap-x-10">
      <div className="lg:col-start-1">
        <TextPanel text={text} maxChars={config.max_text_chars} onChange={setText} />
      </div>
      <Preview preview={preview} current={current} page={style.page} onPage={goTo} paused={tooLong}
               className="mb-2 lg:col-start-2 lg:row-span-3 lg:row-start-1 lg:mb-0" />
      <div className="lg:col-start-1">
        <StyleControls style={style} onChange={(patch) => setStyle((s) => ({ ...s, ...patch }))} />
      </div>
      <div className="lg:col-start-1">
        <ExportPanel libraryId={library.id} text={text} style={style} pageIndex={current}
                     pageCount={preview.pageCount} disabled={tooLong} />
      </div>
    </div>
  );
}
