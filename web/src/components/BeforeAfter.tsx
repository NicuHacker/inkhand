import { useId, useState } from "react";

/** A rectangle of a source image, in the image's own pixels. */
export interface Region {
  top: number;
  height: number;
}

/**
 * One panel of a larger image, shown at full width: the image is the background, scaled to the box's
 * width and shifted so only `region` shows. No cropped copies of the image are needed.
 */
function Panel({ src, size, region, label }: {
  src: string;
  size: { width: number; height: number };
  region: Region;
  label: string;
}) {
  const spare = size.height - region.height;              // background-position % is relative to this
  return (
    <div role="img" aria-label={label} className="w-full bg-white bg-no-repeat"
         style={{
           aspectRatio: `${size.width} / ${region.height}`,
           backgroundImage: `url("${src}")`,
           backgroundSize: "100% auto",
           backgroundPosition: `0 ${spare > 0 ? (region.top / spare) * 100 : 0}%`,
         }} />
  );
}

/**
 * Before/after slider: `before` on the left of the divider, `after` on the right. The divider is a real
 * range input stretched over the picture, so dragging, touch and arrow keys all work and screen
 * readers announce it.
 */
export function BeforeAfter({ src, size, before, after, beforeLabel, afterLabel, beforeAlt, afterAlt, start = 50 }: {
  src: string;
  size: { width: number; height: number };
  before: Region;
  after: Region;
  beforeLabel: string;
  afterLabel: string;
  beforeAlt: string;
  afterAlt: string;
  start?: number;
}) {
  const [pos, setPos] = useState(start);
  const id = useId();
  const tallest = Math.max(before.height, after.height);

  return (
    <figure className="overflow-hidden rounded-2xl bg-white shadow-lg">
      <div className="relative select-none" style={{ aspectRatio: `${size.width} / ${tallest}` }}>
        <div className="absolute inset-0"><Panel src={src} size={size} region={after} label={afterAlt} /></div>
        <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
          <Panel src={src} size={size} region={before} label={beforeAlt} />
        </div>

        <span className="pointer-events-none absolute left-4 top-4 hidden rounded-full bg-black/55 px-3 py-1 text-xs
                         font-medium text-white backdrop-blur-md transition-opacity duration-200 sm:block" style={{ opacity: pos > 12 ? 1 : 0 }}>
          {beforeLabel}
        </span>
        <span className="pointer-events-none absolute right-4 top-4 hidden rounded-full bg-black/55 px-3 py-1 text-xs
                         font-medium text-white backdrop-blur-md transition-opacity duration-200 sm:block" style={{ opacity: pos < 88 ? 1 : 0 }}>
          {afterLabel}
        </span>

        <input id={id} type="range" min={0} max={100} step={1} value={pos}
               onChange={(e) => setPos(Number(e.target.value))}
               aria-label={`Compare: ${beforeLabel} on the left, ${afterLabel} on the right`}
               aria-valuetext={`${pos}% ${beforeLabel.toLowerCase()}`}
               className="peer absolute inset-0 z-10 size-full cursor-ew-resize appearance-none opacity-0" />
        <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 z-0 w-0.5 -translate-x-1/2 bg-white
                                           shadow-[0_0_0_1px_rgba(0,0,0,0.25)]
                                           peer-focus-visible:*:ring-3 peer-focus-visible:*:ring-accent/70"
             style={{ left: `${pos}%` }}>
          <span className="absolute left-1/2 top-1/2 flex size-10 -translate-x-1/2 -translate-y-1/2 items-center
                           justify-center rounded-full bg-white text-[#1d1d1f]
                           shadow-[0_0.5px_4px_rgb(0_0_0/0.12),0_6px_13px_rgb(0_0_0/0.16)]">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2"
                 strokeLinecap="round" strokeLinejoin="round"><path d="m9 18-6-6 6-6M15 6l6 6-6 6" /></svg>
          </span>
        </div>
      </div>
      {/* On narrow screens the picture is short, so the labels sit underneath instead of on top of it. */}
      <figcaption aria-hidden="true" className="flex justify-between bg-panel px-4 py-2 text-xs font-medium text-muted
                                                sm:hidden">
        <span>← {beforeLabel}</span>
        <span>{afterLabel} →</span>
      </figcaption>
    </figure>
  );
}
