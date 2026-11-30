import { useId, type ButtonHTMLAttributes, type ReactNode } from "react";

export function Panel({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-xl border border-line bg-panel p-4 shadow-sm sm:p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id={id} className="text-sm font-semibold tracking-wide text-fg">{title}</h2>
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
      <legend className="mb-1.5 text-xs font-medium text-muted">{label}</legend>
      <div className="inline-flex max-w-full overflow-x-auto rounded-lg border border-line bg-desk/60 p-0.5">
        {options.map((o) => (
          <label key={o.value} className="relative">
            <input type="radio" name={name} value={o.value} checked={value === o.value}
                   onChange={() => onChange(o.value)} className="peer sr-only" />
            <span className="block cursor-pointer whitespace-nowrap rounded-md px-3 py-1 text-sm text-muted transition
                             peer-checked:bg-panel peer-checked:text-fg peer-checked:shadow-sm
                             peer-focus-visible:outline-2 peer-focus-visible:outline-accent">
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
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between">
        <label htmlFor={id} className="text-xs font-medium text-muted">{label}</label>
        <output htmlFor={id} className="text-xs tabular-nums text-fg">{format(value)}</output>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value}
             onChange={(e) => onChange(Number(e.target.value))}
             className="w-full cursor-pointer accent-accent" />
    </div>
  );
}

export function Button({ children, variant = "secondary", className = "", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" }) {
  const look = {
    primary: "bg-accent text-panel hover:opacity-90",
    secondary: "border border-line bg-panel text-fg hover:bg-desk/70",
    ghost: "text-muted hover:text-fg hover:bg-desk/70",
  }[variant];
  return (
    <button type="button" {...props}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium
                        transition disabled:cursor-not-allowed disabled:opacity-50 ${look} ${className}`}>
      {children}
    </button>
  );
}
