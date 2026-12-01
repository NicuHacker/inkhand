import { useId, useState } from "react";
import type { FillFormat, FillOutput } from "../../api/types";
import { INKS, randomSeed } from "../../lib/style";
import type { Output, Plan } from "../../lib/worksheet";
import { AlertIcon, DownloadIcon, ShuffleIcon, Spinner } from "../icons";
import { Button, Panel, Segmented } from "../ui";

const OUTPUTS: { value: FillOutput; label: string }[] = [
  { value: "photo", label: "Photo" },
  { value: "scan", label: "Scan" },
  { value: "a4", label: "A4 page" },
];
const FORMATS: { value: FillFormat; label: string }[] = [
  { value: "jpeg", label: "JPG" },
  { value: "png", label: "PNG" },
  { value: "pdf", label: "PDF" },
];
const HINT: Record<FillOutput, string> = {
  photo: "Your photo with the writing on it.",
  scan: "Straightened, cropped to the page and whitened, like a scan.",
  a4: "The scan centred on an A4 page at 300 dpi, ready to print.",
};
const WORKSHEET_INKS = [{ name: "Dark blue", value: "#161e68" }, ...INKS];

/** "page: 4 lines, size 0.95, 3 left empty" -> something a person can read. */
export function describeFit(log: string): string[] {
  return log.split(" | ").filter(Boolean).map((part, i) => {
    const m = part.match(/(\d+) lines, size ([\d.]+), (\d+) left empty/);
    if (!m) return part;
    const [, lines, size, empty] = m;
    const shrunk = Number(size) < 0.95 ? `, written smaller (${Math.round(Number(size) * 100)}%) to fit` : "";
    const plural = (n: string, word: string) => `${n} ${word}${n === "1" ? "" : "s"}`;
    return `Section ${i + 1}: ${plural(lines!, "line")}${shrunk}${Number(empty) ? `, ${plural(empty!, "line")} left empty` : ""}`;
  });
}

export function OutputPanel({ output, onChange, plan, busy, onPreview, onDownload, fit, error, onStartOver, onRemove }: {
  output: Output;
  onChange: (patch: Partial<Output>) => void;
  plan: Plan;
  busy: "preview" | "download" | null;
  onPreview: () => void;
  onDownload: () => void;
  fit: string[];
  error: string | null;
  onStartOver: () => void;
  onRemove: () => void;
}) {
  const inkName = useId();
  const seedId = useId();
  const [confirming, setConfirming] = useState(false);
  const ready = plan.request !== null;

  return (
    <Panel title="Result">
      <div className="space-y-4">
        <div>
          <Segmented label="Make" value={output.output} options={OUTPUTS} onChange={(o) => onChange({ output: o })} />
          <p className="mt-1 text-xs text-muted">{HINT[output.output]}</p>
        </div>
        <Segmented label="File" value={output.format} options={FORMATS} onChange={(format) => onChange({ format })} />

        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-muted">Ink</legend>
          <div className="flex flex-wrap items-center gap-2">
            {WORKSHEET_INKS.map((ink) => (
              <label key={ink.value} title={ink.name}>
                <input type="radio" name={inkName} value={ink.value} checked={output.ink === ink.value}
                       onChange={() => onChange({ ink: ink.value })} className="peer sr-only" aria-label={ink.name} />
                <span className="block size-6 cursor-pointer rounded-full border border-fg/25 ring-2 ring-transparent
                                 ring-offset-2 ring-offset-panel peer-checked:ring-accent peer-focus-visible:ring-accent/60"
                      style={{ background: ink.value }} />
              </label>
            ))}
            <input type="color" value={output.ink} aria-label="Custom ink colour" onChange={(e) => onChange({ ink: e.target.value })}
                   className="size-6 cursor-pointer rounded-full border-0 bg-transparent p-0" />
          </div>
        </fieldset>

        <div>
          <label htmlFor={seedId} className="mb-1.5 block text-xs font-medium text-muted">Variation</label>
          <div className="flex items-center gap-2">
            <input id={seedId} type="number" min={0} value={output.seed} inputMode="numeric"
                   onChange={(e) => {
                     const seed = Math.trunc(Number(e.target.value));
                     if (Number.isFinite(seed) && seed >= 0) onChange({ seed });
                   }}
                   className="w-24 rounded-lg border border-line bg-panel px-2 py-1 text-sm tabular-nums text-fg
                              focus:border-accent focus:outline-none" />
            <Button onClick={() => onChange({ seed: randomSeed() })}><ShuffleIcon /> New variation</Button>
          </div>
        </div>

        {(plan.blocking.length > 0 || plan.warnings.length > 0) && (
          <ul className="space-y-1.5 text-xs leading-relaxed">
            {plan.blocking.map((m) => <li key={m} className="rounded-lg bg-desk px-3 py-2 text-fg">{m}</li>)}
            {plan.warnings.map((m) => (
              <li key={m} className="flex items-start gap-1.5 rounded-lg bg-warn-soft px-3 py-2 text-warn">
                <AlertIcon className="mt-0.5 shrink-0" />{m}
              </li>
            ))}
          </ul>
        )}

        <div className="grid grid-cols-2 gap-2">
          <Button onClick={onPreview} disabled={!ready || busy !== null}>
            {busy === "preview" && <Spinner />} Preview
          </Button>
          <Button variant="primary" onClick={onDownload} disabled={!ready || busy !== null}>
            {busy === "download" ? <Spinner /> : <DownloadIcon />} Download
          </Button>
        </div>
        {error && <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}
        {fit.length > 0 && (
          <ul aria-label="How the text fitted" className="space-y-0.5 text-xs text-muted">
            {fit.map((f) => <li key={f}>{f}</li>)}
          </ul>
        )}

        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs">
          <Button variant="ghost" className="!px-2 text-xs" onClick={onStartOver}>Start over with another photo</Button>
          {confirming ? (
            <span className="flex items-center gap-1.5 text-fg">
              Delete this photo from the server?
              <Button variant="ghost" className="!px-2 text-xs text-danger" onClick={onRemove}>Delete</Button>
              <Button variant="ghost" className="!px-2 text-xs" onClick={() => setConfirming(false)}>Keep</Button>
            </span>
          ) : (
            <Button variant="ghost" className="!px-2 text-xs" onClick={() => setConfirming(true)}>Delete from server…</Button>
          )}
        </div>
      </div>
    </Panel>
  );
}
