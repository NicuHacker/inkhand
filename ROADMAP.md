# Roadmap

## v0.1 — done
- Ink extraction, ruled/printed line detection, glyph segmentation from a layout file
- Library build with synthesised Romanian characters (ș ț „ ” : ;)
- Text rendering to PNG/JPG/PDF on ruled, blank or custom paper
- Worksheet mode: write on printed lines, paste pictures into frames, flatten/crop/whiten pages
- CLI, synthetic-data test suite

## v0.2 — web app (portfolio centrepiece)
Stack: **FastAPI** backend wrapping the package + **React + Vite + Tailwind** frontend, deployable
on Vercel (frontend) and a small container host (backend), or fully client-side later.

- [x] API: render, samples, libraries + build jobs, glyph listing and toggles, worksheets (#1)
- [ ] Upload samples, run extraction, show progress (API done; no upload screen yet)
- [x] Glyph library grid: every variant on its baseline, toggle a variant on/off (#3)
- [ ] Glyph library: re-crop a variant by dragging
- [ ] Character coverage panel: ~~missing characters~~ (done), confidence per character, "add more samples" hints
- [x] Editor: type text → live preview (debounced), paper presets, ink colour, size, line spacing, seed (#2)
- [x] Export PNG / JPG / PDF (#2)
- [x] Worksheet mode in the browser: upload a page photo, click to pick lines and frame corners
      (replaces hand-written job JSON); draw lines the detector missed (#4)
- [ ] Worksheet mode: more than one page per job, and automatic page-corner detection
- [x] Landing page with a before/after slider (real vs. generated), Vercel/Netlify config for the front end
- [x] README screenshots of the web app (front page, editor, library)
- [ ] Deploy: API container on Fly.io, front end on Vercel; rate limiting before going public

API sketch:
```
POST /samples              multipart photo -> sample id
POST /libraries/{id}/build -> glyph count, missing chars
GET  /libraries/{id}/glyphs
POST /render               {text, style} -> image/pdf
POST /worksheets/fill      {photo, sections, frames, page_quad} -> files
```

## v0.2.x — for friends: anyone with the link, their own handwriting
- [x] **Guided pages**: a writing guide (2 pages, each character 3 times, one pair per line) read from
      any lined notebook page with no layout file; several photos merge into one library; every line
      is reported so it can be checked (`inkhand guide` / `inkhand read`, `GET /api/guide`, `sheets`)
- [ ] Guide and upload screen in the web app, with a check step that shows each line on the photo
- [ ] Add more photos later: more guide pages, or box single letters on any photo (school notebooks)
- [ ] Keep a library while it is used; the browser remembers yours; a private link to bookmark;
      installable as an app
- [ ] Public version without the owner's handwriting; the owner's library private to his link
- [ ] Deploy for free: API on Render, libraries in Supabase Storage, front end on Netlify; rate limits

## v0.3 — accuracy
- [ ] **Automatic template extraction**: detect the 4 corner markers of `inkhand template` sheets,
      warp to the known layout, read every box — no hand-written layout file
- [ ] **Harvest glyphs from running text**: segment natural writing (words → letters with a light OCR
      pass for labels), so fast-writing letter shapes (r, d, a) join the library
- [ ] Per-character confidence (variant count, size/shape consistency)
- [ ] Contextual alternates: pick variants by neighbour (e.g. word-final s), common bigram glyphs
- [ ] Connection strokes for semi-cursive writing
- [ ] Automatic page-corner detection for flattening (currently given in the job file)

## Ideas
- Stroke-based synthesis research path: vectorise glyphs (skeleton + width), animate writing,
  or fine-tune a small online-handwriting model on traced strokes
- Multiple inks and pens (gel, fountain, pencil), paper textures
- Notebook "grid" (squared) paper preset
