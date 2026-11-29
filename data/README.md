# data/

Everything personal lives here and is git-ignored (except this file).

```
data/
  samples/       photos of your handwriting
    alphabet_sheet.jpg     each character written 3x on a notebook page (used by `inkhand extract`)
    paragraph_sample.jpg   natural running text, for comparing generated output against the real thing
    digits_sample.jpg      extra digits
  worksheets/    photos of pages to fill in (`inkhand fill`)
  raw/           output of `inkhand extract`: raw glyph PNGs + glyphs.json
  lib/           output of `inkhand build`: the final library (lib.json + glyphs/)
```

Glyph PNGs are 8-bit ink alpha (255 = ink). Every entry stores `baseline` (px from the top of the PNG)
and `sp`, the line spacing of the sheet it came from; all rendering scales are relative to `sp`.
