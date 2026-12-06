import { useId, type ButtonHTMLAttributes, type CSSProperties, type ReactNode } from "react";

/** A white card on the gray app background, with a title row. */
export function Panel({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl bg-panel p-5 shadow-sm">
      <div className="mb-4 flex min-h-8 items-center justify-between gap-3">
        <h2 id={id} className="text-[17px] font-semibold tracking-[-0.022em] text-fg">{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

/** A row of mutually exclusive choices, built on real radio inputs (keyboard and screen-reader friendly). */
export function Segmented<T extends string>({ label, value, options, onChange }: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset>
      <legend className="mb-2 text-[13px] text-muted">{label}</legend>
      <div className="inline-flex max-w-full overflow-x-auto rounded-lg bg-fill p-0.5">
        {options.map((o) => (
          <label key={o.value} className="relative">
            <input type="radio" name={name} value={o.value} checked={value === o.value}
                   onChange={() => onChange(o.value)} className="peer sr-only" />
            <span className="block cursor-pointer whitespace-nowrap rounded-md px-3.5 py-1 text-[13px] font-medium
                             text-fg transition-[background-color,box-shadow] duration-200
                             peer-checked:bg-segment peer-checked:shadow-[0_3px_8px_rgb(0_0_0/0.12),0_3px_1px_rgb(0_0_0/0.04)]
                             peer-focus-visible:outline-3 peer-focus-visible:outline-accent/70">
              {o.label}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Slider({ label, value, range, format, onChange }: {
  label: string;
  value: number;
  range: readonly [number, number, number];
  format: (value: number) => string;
  onChange: (value: number) => void;
}) {
  const id = useId();
  const [min, max, step] = range;
  const fill = max > min ? ((value - min) / (max - min)) * 100 : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <label htmlFor={id} className="text-[13px] text-muted">{label}</label>
        <output htmlFor={id} className="text-[13px] tabular-nums text-fg">{format(value)}</output>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value}
             onChange={(e) => onChange(Number(e.target.value))}
             className="slider w-full" style={{ "--fill": `${fill}%` } as CSSProperties} />
    </div>
  );
}

/**
 * Capsule buttons. `primary` is the one filled action of a view, `secondary` a gray fill, `ghost` blue
 * text only (tertiary and inline actions).
 */
export function Button({ children, variant = "secondary", className = "", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" }) {
  const look = {
    primary: "bg-accent text-on-accent enabled:hover:bg-accent-hover",
    secondary: "bg-fill text-fg enabled:hover:bg-fill-strong",
    ghost: "text-link enabled:hover:bg-fill",
  }[variant];
  return (
    <button type="button" {...props}
            className={`inline-flex min-h-8 items-center justify-center gap-1.5 rounded-full px-4 py-1.5 text-sm
                        font-medium transition-[background-color,opacity,transform] duration-150
                        enabled:active:scale-[0.97] enabled:active:opacity-80
                        disabled:cursor-not-allowed disabled:opacity-40 ${look} ${className}`}>
      {children}
    </button>
  );
}

/** Shared look of text inputs, number fields and selects: a filled field, no border. */
export const FIELD = "rounded-lg bg-fill px-3 py-1.5 text-sm text-fg placeholder:text-muted " +
  "focus:bg-panel focus:outline-none focus:ring-3 focus:ring-accent/40";
