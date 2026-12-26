const CEDILLA: Record<string, string> = { "ş": "ș", "ţ": "ț", "Ş": "Ș", "Ţ": "Ț" };

/**
 * Tidy what the text reader returns into text for the editor. The reader keeps the photo's line breaks;
 * here the lines of a paragraph are joined again (also across a word split with a hyphen at the end of
 * a line), paragraphs are separated by a blank line, like the sample text, and ş ţ become ș ț.
 */
export function tidyOcrText(raw: string): string {
  // the reader often gives the old cedilla letters; Romanian is written with the comma below
  const paragraphs = raw.replace(/\r/g, "").replace(/[şţŞŢ]/g, (c) => CEDILLA[c]!).split(/\n\s*\n/);
  return paragraphs
    .map((p) => p.split("\n").map((l) => l.trim()).filter(Boolean)
      .reduce((acc, line) => {
        if (!acc) return line;
        if (/\p{Ll}-$/u.test(acc) && /^\p{Ll}/u.test(line)) {
          // "împăr-" + "țit" -> "împărțit"; but Romanian joins short words with a real hyphen
          // ("s-a", "n-am", "într-o", "mi-ai"), so keep the hyphen when either side is one of those
          const before = acc.match(/(\p{L}+)-$/u)?.[1] ?? "";
          const after = line.match(/^\p{L}+/u)?.[0] ?? "";
          const real = before.length <= 2 || after.length <= 2 || /(?:într|dintr|printr)$/iu.test(before);
          return real ? acc + line : acc.slice(0, -1) + line;
        }
        return `${acc} ${line}`;
      }, "")
      .replace(/[ \t]{2,}/g, " "))
    .filter(Boolean)
    .join("\n\n");
}

/** Put text read from a photo into the editor: it replaces empty or sample text, otherwise it is added at the end. */
export function withReadText(current: string, read: string, sample: string): string {
  const keep = current.trim();
  return !keep || current === sample ? read : `${current.replace(/\s+$/, "")}\n\n${read}`;
}

/** One line as the reader found it: its text, how sure it is (0..100) and where it sits in the photo. */
export interface ReadLine {
  text: string;
  confidence: number;
  bbox: { x0: number; y0: number; x1: number; y1: number };
}

const MIN_CONFIDENCE = 50;      // below this a "line" is usually a smudge, an edge or a picture

/**
 * Text from the lines the reader found, with paragraphs worked out from the page itself (the reader puts
 * almost every line in a paragraph of its own). A new paragraph starts after a bigger gap than usual
 * between lines, or after a short line that ends a sentence. Unsure lines are dropped.
 */
export function textFromLines(lines: ReadLine[]): string {
  const kept = lines.filter((l) => l.confidence >= MIN_CONFIDENCE && (l.text.match(/\p{L}/gu)?.length ?? 0) >= 2);
  if (!kept.length) return "";
  const pitches = kept.slice(1).map((l, i) => l.bbox.y0 - kept[i]!.bbox.y0).sort((a, b) => a - b);
  const pitch = pitches.length ? pitches[Math.floor(pitches.length / 2)]! : 0;
  const right = Math.max(...kept.map((l) => l.bbox.x1));
  const left = Math.min(...kept.map((l) => l.bbox.x0));
  let out = kept[0]!.text.trim();
  for (let i = 1; i < kept.length; i++) {
    const prev = kept[i - 1]!, line = kept[i]!;
    const gap = line.bbox.y0 - prev.bbox.y0;
    const short = prev.bbox.x1 < right - 0.15 * (right - left);
    const ends = /[.!?:;…"”]$/u.test(prev.text.trim());
    out += (pitch && gap > 1.6 * pitch) || (short && ends) ? "\n\n" : "\n";
    out += line.text.trim();
  }
  return tidyOcrText(out);
}
