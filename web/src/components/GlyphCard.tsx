import { glyphImageUrl } from "../api/client";
import type { GlyphChar, Variant } from "../api/types";

/** Glyphs are drawn at this many CSS px per source line spacing, all on one shared baseline. */
const PX_PER_SP = 40;
const ABOVE = 1.3;   // room above the baseline, in line spacings (tallest real glyph: 1.22)
const BELOW = 0.72;  // room below it (deepest descender: 0.67)
const BASELINE_Y = ABOVE * PX_PER_SP;
const TILE_H = (ABOVE + BELOW) * PX_PER_SP;

export function charLabel(char: string): string {
  return `“${char}”`;
}

function VariantTile({ variant, index, char, ink, editable, onToggle }: {
  variant: Variant;
  index: number;
  char: string;
  ink: string;
  editable: boolean;
  onToggle: (variant: Variant) => void;
}) {
  const scale = PX_PER_SP / variant.sp;
  const w = variant.width * scale;
  const h = variant.height * scale;
  const state = variant.enabled ? "on" : "off";
  return (
    <button
      type="button"
      aria-pressed={variant.enabled}
      aria-label={`${charLabel(char)} variant ${index + 1}, ${state}`}
      title={editable
        ? (variant.enabled ? "In use. Click to stop using this variant." : "Not used. Click to use it again.")
        : "This library is read-only here."}
      disabled={!editable}
      onClick={() => onToggle(variant)}
      className={`group relative shrink-0 overflow-hidden rounded-md bg-white transition
                  enabled:cursor-pointer enabled:hover:ring-2 enabled:hover:ring-accent/40
                  disabled:cursor-default
                  ${variant.enabled ? "border border-line" : "border border-dashed border-muted/60"}`}
      style={{ width: Math.max(28, Math.round(w) + 10), height: TILE_H }}
    >
      <span aria-hidden="true" className="absolute inset-x-1 border-t border-[#9fc0e4]" style={{ top: BASELINE_Y }} />
      <img
        src={glyphImageUrl(variant, ink)}
        alt=""
        draggable={false}
        loading="lazy"
        className={`absolute left-1/2 max-w-none -translate-x-1/2 transition-opacity
                    ${variant.enabled ? "opacity-100" : "opacity-20"}`}
        style={{ top: BASELINE_Y - variant.baseline * scale, width: w, height: h }}
      />
      {!variant.enabled && (
        <span aria-hidden="true"
              className="absolute bottom-1 left-1/2 -translate-x-1/2 rounded bg-fg/75 px-1 text-[10px] font-medium
                         uppercase tracking-wide text-panel">
          off
        </span>
      )}
    </button>
  );
}

export function GlyphCard({ glyph, ink, editable, onToggle }: {
  glyph: GlyphChar;
  ink: string;
  editable: boolean;
  onToggle: (variant: Variant) => void;
}) {
  const on = glyph.variants.filter((v) => v.enabled).length;
  return (
    <li className="rounded-xl border border-line bg-panel p-3 shadow-sm">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="font-serif text-2xl leading-none text-fg">{glyph.char}</span>
        <span className="text-[11px] tabular-nums text-muted">
          {glyph.codepoint} · {on}/{glyph.variants.length} on
        </span>
      </div>
      <div role="group" aria-label={`Variants of ${charLabel(glyph.char)}`} className="flex flex-wrap gap-1.5">
        {glyph.variants.map((v, i) => (
          <VariantTile key={v.id} variant={v} index={i} char={glyph.char} ink={ink} editable={editable}
                       onToggle={onToggle} />
        ))}
      </div>
      {on === 0 && (
        <p className="mt-2 text-xs text-warn">
          Every variant is off, so {charLabel(glyph.char)} won't be written.
        </p>
      )}
    </li>
  );
}
