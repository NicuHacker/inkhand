import { useId } from "react";
import type { Style } from "../api/types";
import { DEFAULT_STYLE, INKS, PAGE_SIZES, PAPERS, randomSeed, RANGES } from "../lib/style";
import { ShuffleIcon } from "./icons";
import { Button, Panel, Segmented, Slider } from "./ui";

const PEN = ["Fine", "Medium", "Bold", "Extra bold"];

export function StyleControls({ style, onChange }: { style: Style; onChange: (patch: Partial<Style>) => void }) {
  const inkName = useId();
  const customId = useId();
  const seedId = useId();
  const indentId = useId();
  const isPreset = INKS.some((i) => i.value === style.ink);

  return (
    <Panel title="Look" actions={
      <Button variant="ghost" onClick={() => onChange(DEFAULT_STYLE)}>Reset</Button>
    }>
      <div className="space-y-5">
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-muted">Ink</legend>
          <div className="flex flex-wrap items-center gap-2">
            {INKS.map((ink) => (
              <label key={ink.value} title={ink.name} className="relative">
                <input type="radio" name={inkName} value={ink.value} checked={style.ink === ink.value}
                       onChange={() => onChange({ ink: ink.value })} className="peer sr-only" aria-label={ink.name} />
                <span className="block size-7 cursor-pointer rounded-full border border-fg/25 ring-2 ring-transparent ring-offset-2
                                 ring-offset-panel transition peer-checked:ring-accent
                                 peer-focus-visible:ring-accent/60"
                      style={{ background: ink.value }} />
              </label>
            ))}
            <label htmlFor={customId}
                   className={`flex cursor-pointer items-center gap-1.5 rounded-full border px-2 py-1 text-xs
                               ${isPreset ? "border-line text-muted" : "border-accent text-fg"}`}>
              <input id={customId} type="color" value={style.ink} onChange={(e) => onChange({ ink: e.target.value })}
                     className="size-4 cursor-pointer rounded-full border-0 bg-transparent p-0" />
              Custom
            </label>
          </div>
        </fieldset>

        <div className="flex flex-wrap gap-x-6 gap-y-4">
          <Segmented label="Paper" value={style.paper} options={PAPERS} onChange={(paper) => onChange({ paper })} />
          <Segmented label="Page" value={style.page} options={PAGE_SIZES} onChange={(page) => onChange({ page })} />
        </div>

        <Slider label="Letter size" value={style.size} range={RANGES.size}
                format={(v) => `${Math.round(v * 100)}%`} onChange={(size) => onChange({ size })} />
        <Slider label="Line spacing" value={style.line_mm} range={RANGES.line_mm}
                format={(v) => `${v.toFixed(1)} mm`} onChange={(line_mm) => onChange({ line_mm })} />
        <Slider label="Pen" value={style.bold} range={RANGES.bold}
                format={(v) => PEN[v] ?? String(v)} onChange={(bold) => onChange({ bold })} />

        <div className="flex items-center gap-2">
          <input id={indentId} type="checkbox" checked={style.indent}
                 onChange={(e) => onChange({ indent: e.target.checked })} className="size-4 accent-accent" />
          <label htmlFor={indentId} className="text-sm text-fg">Indent paragraphs</label>
        </div>

        <div>
          <label htmlFor={seedId} className="mb-1.5 block text-xs font-medium text-muted">Variation</label>
          <div className="flex items-center gap-2">
            <input id={seedId} type="number" min={0} value={style.seed} inputMode="numeric"
                   onChange={(e) => {
                     const seed = Math.trunc(Number(e.target.value));
                     if (Number.isFinite(seed) && seed >= 0) onChange({ seed });
                   }}
                   className="w-28 rounded-lg border border-line bg-panel px-2 py-1 text-sm tabular-nums text-fg
                              focus:border-accent focus:outline-none" />
            <Button onClick={() => onChange({ seed: randomSeed() })}>
              <ShuffleIcon /> New variation
            </Button>
          </div>
          <p className="mt-1.5 text-xs text-muted">The same variation always writes the same page.</p>
        </div>
      </div>
    </Panel>
  );
}
