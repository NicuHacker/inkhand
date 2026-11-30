import { useId, useState } from "react";
import type { ApiConfig, GlyphChar, Library } from "./api/types";
import { charLabel, GlyphCard } from "./components/GlyphCard";
import { AlertIcon, Spinner } from "./components/icons";
import { Button, Panel, Segmented } from "./components/ui";
import { useGlyphs } from "./hooks/useGlyphs";
import { storedInk } from "./lib/style";

type Group = "all" | "letters" | "digits" | "marks" | "off";

const GROUPS: { value: Group; label: string }[] = [
  { value: "all", label: "All" },
  { value: "letters", label: "Letters" },
  { value: "digits", label: "Digits" },
  { value: "marks", label: "Punctuation" },
  { value: "off", label: "Switched off" },
];

function inGroup(c: GlyphChar, group: Group): boolean {
  switch (group) {
    case "letters": return /\p{L}/u.test(c.char);
    case "digits": return /\p{N}/u.test(c.char);
    case "marks": return !/[\p{L}\p{N}]/u.test(c.char);
    case "off": return c.variants.some((v) => !v.enabled);
    default: return true;
  }
}

const collator = new Intl.Collator("ro", { caseFirst: "upper" });
const kind = (ch: string) => (/\p{L}/u.test(ch) ? 0 : /\p{N}/u.test(ch) ? 1 : 2);

/** Letters in Romanian alphabetical order (A a Ă ă Â â B b …), then digits, then punctuation. */
export function sortChars(chars: GlyphChar[]): GlyphChar[] {
  return [...chars].sort((a, b) => kind(a.char) - kind(b.char) || collator.compare(a.char, b.char));
}

/** The characters typed in the search box, in the order typed, if the library has them. */
function searched(chars: GlyphChar[], query: string): GlyphChar[] {
  const byChar = new Map(chars.map((c) => [c.char, c]));
  return [...new Set(query.replace(/\s/g, ""))].flatMap((ch) => byChar.get(ch) ?? []);
}

/** Every character of the library with all of its variants; switch variants on or off. */
export function LibraryPage({ library, config, onChanged }: {
  library: Library;
  config: ApiConfig;
  onChanged: () => void;
}) {
  const { load, setEnabled, saving, saveError, dismissError } = useGlyphs(library.id, onChanged);
  const [group, setGroup] = useState<Group>("all");
  const [query, setQuery] = useState("");
  const [ink] = useState(storedInk);
  const searchId = useId();
  const editable = !library.is_demo || config.demo_editable;

  if (load.status === "loading") {
    return <p role="status" className="mt-16 flex items-center justify-center gap-2 text-muted"><Spinner /> Loading glyphs…</p>;
  }
  if (load.status === "error") {
    return <p role="alert" className="mx-auto mt-10 max-w-xl rounded-lg bg-danger-soft px-4 py-3 text-danger">
      Couldn't load the glyphs: {load.error.message}</p>;
  }

  const chars = sortChars(load.chars);
  const shown = query.trim() ? searched(chars, query) : chars.filter((c) => inGroup(c, group));
  const off = chars.flatMap((c) => c.variants.filter((v) => !v.enabled).map((v) => v.id));
  const total = chars.reduce((n, c) => n + c.variants.length, 0);

  return (
    <div className="space-y-5">
      <Panel title="Your glyph library" actions={saving && <span className="flex items-center gap-1.5 text-xs text-muted"><Spinner /> Saving…</span>}>
        <div className="space-y-3 text-sm leading-relaxed">
          <p className="text-fg">
            <span className="font-semibold">{chars.length}</span> characters ·{" "}
            <span className="font-semibold">{total - off.length}</span> of {total} variants in use
          </p>
          <p className="text-muted">
            Every letter you write is picked at random from its variants that are on, never the same one twice in a
            row. Switch off a variant that came out badly, and it won't be used again.
          </p>
          {library.missing.length > 0 ? (
            <p className="text-warn">
              Not in this library: <span className="font-semibold">{library.missing.join(" ")}</span>. Text with
              these characters is written without them.
            </p>
          ) : (
            <p className="text-muted">It covers the whole Romanian alphabet, digits and the usual punctuation.</p>
          )}
          {!editable && (
            <p className="rounded-lg bg-accent-soft px-3 py-2 text-fg">
              This is the demo library, which is read-only here. Start the API with <code>--demo-editable</code> to
              change it locally.
            </p>
          )}
          {editable && off.length > 0 && (
            <Button onClick={() => setEnabled(off, true)} disabled={saving}>
              Turn all {off.length} back on
            </Button>
          )}
        </div>
      </Panel>

      {saveError && (
        <div role="alert" className="flex items-start justify-between gap-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
          <span className="flex items-start gap-2"><AlertIcon className="mt-0.5 shrink-0" />{saveError}</span>
          <Button variant="ghost" onClick={dismissError} className="!py-0.5 text-danger">Dismiss</Button>
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4">
        <Segmented label="Show" value={group} options={GROUPS} onChange={(g) => { setGroup(g); setQuery(""); }} />
        <div>
          <label htmlFor={searchId} className="mb-1.5 block text-xs font-medium text-muted">Find characters</label>
          <input id={searchId} type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                 placeholder="e.g. ășț" autoComplete="off" spellCheck={false}
                 className="w-48 rounded-lg border border-line bg-panel px-3 py-1.5 text-sm text-fg
                            placeholder:text-muted/70 focus:border-accent focus:outline-none" />
        </div>
      </div>

      {shown.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted">
          {query.trim()
            ? `None of ${[...new Set(query.replace(/\s/g, ""))].map(charLabel).join(", ")} is in this library.`
            : group === "off" ? "Every variant is in use." : "Nothing here."}
        </p>
      ) : (
        <ul aria-label="Characters" className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(150px,1fr))]
                                                  sm:[grid-template-columns:repeat(auto-fill,minmax(200px,1fr))]">
          {shown.map((c) => (
            <GlyphCard key={c.char} glyph={c} ink={ink} editable={editable}
                       onToggle={(v) => setEnabled([v.id], !v.enabled)} />
          ))}
        </ul>
      )}
    </div>
  );
}
