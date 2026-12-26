import { describe, expect, it } from "vitest";
import { textFromLines, tidyOcrText, withReadText } from "./ocrText";

describe("tidyOcrText", () => {
  it("joins the lines of a paragraph and keeps paragraphs apart", () => {
    const raw = "Studiază sursele\n  A-D. Scrie un eseu \n\n\nTema: Reformele\nîmpăraților romani.\n";
    expect(tidyOcrText(raw)).toBe("Studiază sursele A-D. Scrie un eseu\n\nTema: Reformele împăraților romani.");
  });

  it("joins a word split across two lines, but keeps real hyphens", () => {
    expect(tidyOcrText("Imperiul a fost împăr-\nțit în 395.")).toBe("Imperiul a fost împărțit în 395.");
    expect(tidyOcrText("geniul Romei s-\na stins")).toBe("geniul Romei s-a stins");
    expect(tidyOcrText("anii 379-\n395")).toBe("anii 379- 395");
    expect(tidyOcrText("ajungând într-\no criză")).toBe("ajungând într-o criză");
  });

  it("drops empty paragraphs, extra spaces and Windows line ends", () => {
    expect(tidyOcrText("\r\n  \r\nUnu   doi\r\n\r\n \r\n")).toBe("Unu doi");
    expect(tidyOcrText("   \n\n ")).toBe("");
  });
});

describe("withReadText", () => {
  const SAMPLE = "Dragă jurnalule,";
  it("replaces empty or sample text", () => {
    expect(withReadText("", "citit", SAMPLE)).toBe("citit");
    expect(withReadText("  \n", "citit", SAMPLE)).toBe("citit");
    expect(withReadText(SAMPLE, "citit", SAMPLE)).toBe("citit");
  });

  it("adds to your own text as a new paragraph", () => {
    expect(withReadText("Textul meu.\n", "citit", SAMPLE)).toBe("Textul meu.\n\ncitit");
  });
});

describe("textFromLines", () => {
  const line = (text: string, y: number, x1 = 1000, confidence = 90) =>
    ({ text, confidence, bbox: { x0: 60, y0: y, x1, y1: y + 30 } });

  it("starts paragraphs after a short line that ends a sentence, or after a wide gap", () => {
    const lines = [
      line("Utilizează sursele și cunoștințele obținute anterior pentru a", 50),
      line("redacta un eseu la tema propusă.", 110, 600),
      line("În textul tău formulează argumente relevante, corecte din punct", 170),
      line("de vedere științific", 230, 500),
      line("Sursa A.", 400, 300),
    ];
    expect(textFromLines(lines)).toBe(
      "Utilizează sursele și cunoștințele obținute anterior pentru a redacta un eseu la tema propusă.\n\n"
      + "În textul tău formulează argumente relevante, corecte din punct de vedere științific\n\nSursa A.");
  });

  it("drops lines the reader is unsure of and specks without letters, and fixes cedillas", () => {
    const lines = [line("aaa E O", 10, 300, 28), line("Ştiinţa şi arta.", 50), line("| . -", 110, 200, 70)];
    expect(textFromLines(lines)).toBe("Știința și arta.");
    expect(textFromLines([line("mmm", 10, 200, 20)])).toBe("");
  });
});
