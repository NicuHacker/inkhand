import { describe, expect, it } from "vitest";
import { DEFAULT_STYLE, MAX_SEED, pageAspect, randomSeed, sanitizeStyle } from "./style";

describe("sanitizeStyle", () => {
  it("falls back to defaults for missing or broken input", () => {
    expect(sanitizeStyle(undefined)).toEqual(DEFAULT_STYLE);
    expect(sanitizeStyle("not an object")).toEqual(DEFAULT_STYLE);
    expect(sanitizeStyle({ paper: "../etc/passwd", ink: "blue", page: "a3" })).toEqual(DEFAULT_STYLE);
  });

  it("keeps valid values and clamps numbers into the API's ranges", () => {
    const s = sanitizeStyle({ paper: "blank", page: "letter", line_mm: 99, size: 0.1, ink: "#AABBCC", bold: 2.6,
                              indent: false, seed: -5 });
    expect(s).toEqual({ paper: "blank", page: "letter", line_mm: 16, size: 0.6, ink: "#aabbcc", bold: 3,
                        indent: false, seed: 0 });
  });
});

describe("helpers", () => {
  it("gives page aspect ratios", () => {
    expect(pageAspect("a4")).toBeCloseTo(210 / 297);
    expect(pageAspect("letter")).toBeCloseTo(8.5 / 11);
  });

  it("makes seeds the API accepts", () => {
    for (let i = 0; i < 50; i++) {
      const s = randomSeed();
      expect(Number.isInteger(s) && s >= 0 && s < MAX_SEED).toBe(true);
    }
  });
});
