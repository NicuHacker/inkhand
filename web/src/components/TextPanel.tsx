import { useId } from "react";
import { SAMPLE_TEXT } from "../lib/style";
import { Button, Panel } from "./ui";

export function TextPanel({ text, maxChars, onChange }: {
  text: string;
  maxChars: number;
  onChange: (text: string) => void;
}) {
  const id = useId();
  const counterId = useId();
  const over = text.length > maxChars;
  return (
    <Panel title="Text" actions={
      <div className="flex gap-1">
        <Button variant="ghost" onClick={() => onChange(SAMPLE_TEXT)} disabled={text === SAMPLE_TEXT}>Sample</Button>
        <Button variant="ghost" onClick={() => onChange("")} disabled={text === ""}>Clear</Button>
      </div>
    }>
      <label htmlFor={id} className="sr-only">Text to write by hand</label>
      <textarea
        id={id}
        value={text}
        onChange={(e) => onChange(e.target.value)}
        rows={9}
        spellCheck
        aria-describedby={counterId}
        aria-invalid={over}
        placeholder="Type or paste anything…"
        className="block w-full resize-y rounded-lg bg-fill px-3.5 py-2.5 text-[17px] leading-[1.47]
                   text-fg placeholder:text-muted focus:bg-panel focus:outline-none focus:ring-3 focus:ring-accent/40"
      />
      <p id={counterId} className={`mt-1.5 text-right text-xs tabular-nums ${over ? "text-danger" : "text-muted"}`}>
        {over && "Too long to write: shorten it. "}
        {text.length.toLocaleString()} / {maxChars.toLocaleString()}
      </p>
    </Panel>
  );
}
