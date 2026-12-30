# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is
`inkhand` reproduces one person's handwriting (the repo owner, Nicu) from phone photos. It extracts real
glyphs from an alphabet sheet into a library with several variants per character, then renders new
text with natural variation. It can also write directly onto photographed worksheets. It does not use
fonts or ML. It is a portfolio project, so code quality, docs, and visuals matter.

## Commands
```bash
pip install -e ".[dev,api]"
pytest -q                                   # synthetic glyph set, no personal data needed
ruff check src tests
inkhand-api --demo-lib data/lib --demo-editable --reload   # API on :8000, docs at /docs (or python -m inkhand_api.main ...)
npm --prefix web run dev                    # web app on :5173 (app at /write), proxies /api to :8000
npm --prefix web test; npm --prefix web run lint; npm --prefix web run typecheck

inkhand extract data/samples/alphabet_sheet.jpg layouts/nicu_alphabet_sheet.json   # -> data/raw
inkhand build --layout layouts/nicu_alphabet_sheet.json                            # -> data/lib
inkhand guide                                    # what friends write on each page (no layout file needed)
inkhand read photo.jpg --page 1 --out data/raw_guided/1   # read a guided page (+ report.jpg to check)
inkhand build --raw data/raw_guided/1 --raw data/raw_guided/2 --lib data/lib_friend    # merge pages
python scripts/check_guided.py                   # guided reader vs. the hand-made layout of Nicu's sheet
inkhand write examples/sample.txt out/sample.jpg --seed 2
inkhand contact --out out/contact.png
inkhand lines data/worksheets/page_99.jpg
inkhand fill examples/genealogy-lab/job.json --out out/lab
```
After touching extraction or library code, rerun `extract` + `build` + `contact`. Then open
`out/contact.png` and a rendered page and look at them. Visual regressions don't show up in unit tests.

## Pipeline and where things live
1. `ink.py`: soft ink mask = darkness after dividing by a median-blurred paper estimate, from G/R channels.
2. `rules.py`: `notebook_rules` (light-blue rules, strip peaks + robust poly fit) and `printed_lines` (dark worksheet lines).
3. `extract.py`: `SheetExtractor`, driven by a layout JSON in `layouts/`; `merge_raw` joins several sheets.
   `guided.py`: `GuidedSheet` reads a page of the writing guide (`GUIDE`) on any lined paper, with no
   layout: scale to `SP` = 74, trace the bending ruled lines (`rules.notebook_rule_curves`), give each
   piece of ink to its line, split each line into groups of three with a small dynamic programme, and
   report every line (`ok`, `unsure`, `unclear`, `missing`) instead of guessing.
4. `library.py`: `build_library` drops bad variants, `clean`s crumbs, and synthesises `,` `Ș` `ș` `:` `;` `„` `”` `–` from real strokes.
5. `hand.py`: `Hand` (variant picking, aliases ş→ș), `transform`, `Variation`, `word_glyphs`.
6. `render.py`: `PageStyle`, `layout` (word wrap + line drift), `render_text`.
7. `compose.py`: alpha accumulation, the `pen` look, `ink_on_white` vs `ink_on_photo` (multiply).
8. `worksheet.py`: `fit_on_lines` (shrinks until text fits), `paste_in_quad`, `flatten_page`, `fill_page`
   (arrays in, `FilledPage` out), `run_job` (the job-file wrapper around it).
   `paper.py`: `find_sheet` (corners of a light sheet on a darker table, None if the paper runs off the
   photo) and `write_on_sheet` (lay text out on invisible lines of a flat page, warp the ink onto the photo).

The web API lives in `src/inkhand_api/`. `engine.py` is the only module there that imports `inkhand`; routers
call it and never the engine directly. `store.py` owns everything on disk under `var/`.

## Web app conventions (`web/`)
- **The web app holds no handwriting logic.** Everything visual about the writing comes from `POST /api/render`;
  the app only collects inputs and shows pages. Types in `web/src/api/types.ts` mirror `schemas.py`: change both.
- **Live preview = `useRender`.** A request is identified by its serialised inputs; the newest key aborts the one in
  flight, and "pending" means "the key on screen is not the current key". Don't add a second fetch path for previews.
- **React Hooks lint rules are on** (incl. `set-state-in-effect`, `refs`, `purity`): set state only in async
  callbacks inside effects, derive everything else during render.
- **No third-party requests** from the page: no web fonts, icon CDNs or analytics. The text reader
  (Tesseract.js, `lib/ocr.ts`) would fetch its worker, core and language files from a CDN by default:
  `scripts/ocr-assets.mjs` copies them into `public/ocr/` (git-ignored) before `dev` and `build`, and
  `readPhotoText` points every path there. Its paragraph logic is in `lib/ocrText.ts` (unit tested).
- **Apple-style design.** Colours, radii and shadows are theme tokens in `web/src/index.css` (light, dark and
  increased contrast): use them, don't invent new values. Blue (`accent`, `link`) means "you can press this";
  cards are `bg-panel` on the gray `desk`, fields and tracks are `bg-fill`, buttons are capsules (`ui.tsx`).
  The handwritten page and glyph tiles always stay white paper.
- **Four pages, no router library:** `useRoute` (History API) switches Home `/`, Write `/write`, Library `/library`
  and Worksheet `/worksheet`; keep `?library=<id>` in links (`hrefOf`). Home must render without the API. Glyphs
  are shown with `?ink=` (RGBA from the API), never as raw masks.
- **The landing page uses `docs/images` directly** (imported from `../docs/images`; the slider shows panels of
  `real_vs_generated.jpg` with CSS, no cropped copies). `vite.config.ts` opens only that folder to the dev server:
  never widen `server.fs.allow` to the repository root, which would expose `data/`.
- **Worksheet mode:** all state and geometry live in `web/src/lib/worksheet.ts` (a reducer plus pure functions, unit
  tested); components only draw and dispatch. Every coordinate is in the photo's own pixels, the API's space; the
  overlay is an SVG with that viewBox. A section sends detected line indices and drawn lines together; the API
  merges them top to bottom.
- **Private site:** when `config.private` and the browser isn't signed in, `useLibrary` gives `locked` and
  the app shows `PrivateScreen` (a tour of the page from `docs/images` + the sign-in) without asking for the
  library. 502/503/504 mean the free server is waking up: `useLibrary` asks again for about 75 s.
- Tests fake the API behind `fetch` (`web/src/test/fakeApi.ts`), so they need no server. After UI changes, also run
  the app against the real API and look at it, in light and dark mode and at phone width.

## API conventions
- **Render with `hand.fresh(...)`, never with a shared `Hand`.** `Hand` remembers the last variant per
  letter; `fresh()` shares the decoded glyphs but resets that memory and applies the disabled set, so the
  same seed always gives the same bytes. `HandCache` holds the shared, decoded copies.
- **Never let request data become a path.** Ids are validated against `ID_RE` (or `"demo"`) before any
  filesystem access, layout names against `LAYOUT_ID`, variant ids against `VARIANT_ID`. `StyleIn.paper` is a
  literal, never a file path (`PageStyle.paper` would accept one).
- **Errors.** Raise `ValueError` with a sentence for the user in engine/job code; anything else is logged
  and the client gets a generic message. `store.NotFound` becomes a 404.
- **Owner-only mode.** With `INKHAND_OWNER_PASSWORD` set, `owner.py` refuses every route but `/api/healthz`,
  `/api/config` and `/api/session` to anyone without the sign-in cookie (an HMAC of the password). A new
  route is locked by default; add it to `owner.PUBLIC` only if visitors must see it. On free hosting the
  library comes from `INKHAND_DEMO_LIB_URL` (`remote_lib.py`): never put it in the repository or the image.
  Deployment: `deploy/README.md`, `render.yaml`, `netlify.toml`, `web/public/_redirects`.
- **The demo library's files are never written.** Its variant toggles go to `var/libraries/demo/` and are
  refused unless `INKHAND_DEMO_EDITABLE` is set (on a public server every visitor would share them).
- API tests use the synthetic library as the demo and monkeypatch `engine.build`; real extraction can't run
  in tests without personal data. After touching the build path, run the real sheet through the API by hand.

## Conventions and gotchas
- **Units.** Glyph metrics are in source pixels, with `sp` = the source sheet's rule spacing (74 px for Nicu's
  sheet). Render scale = target line spacing / `sp` × size. Don't hard-code pixel sizes; express them as
  fractions of line spacing.
- **Layout coordinates** in `layouts/*.json` are "display units" (the photo scaled to 1008 px wide). Multiply
  by `scale` (1.5) to get real pixels. Rows are numbered by ruled line; `rule_index_offset` maps row → detected rule.
- **Determinism.** Everything random goes through a single `np.random.Generator` passed in; same seed means the
  same output (there's a test for this). `fit_on_lines` saves and restores the RNG state between size attempts.
- The extraction heuristics in `extract.py` (`_window`, the `DESCENDERS` and `MARKS` sets, cutting bridges between
  rows, ruled-line remnants) were tuned visually on the real sheet. If you change them, compare the glyph
  counts (currently 82 chars / 251 raw variants → 90 chars / 275 glyphs) and the contact sheet before and after.
- **The guided reader** is checked on Nicu's real sheet with `scripts/check_guided.py` (66 of 72 groups;
  the misses are letters written off the line), and on a real guide page written in two columns with a
  pale pen on a speckled desk: `inkhand read data/samples/guide_page1.jpg --page 1` (18 of 21 lines `ok`,
  the rest `unsure`; look at `report.jpg`). Run both after changing `guided.py`, `rules.py` or `ink.py`, and keep
  `pytest tests/test_guided.py` green: those pages are drawn from the synthetic glyphs. It must stay
  deterministic: no probabilistic OpenCV calls (e.g. `HoughLinesP`).
- Text and comments are in English. User-facing sample text is in Romanian, the writer's language.
- Glyph PNGs are 8-bit alpha (255 = ink). Never save glyphs as JPEG.

## Privacy (important)
- `data/` holds the owner's handwriting, worksheet photos (copyrighted textbook pages), and family details.
  It is git-ignored and must stay out of commits. The same goes for `examples/genealogy-lab/job.json`
  (it contains family names) and anything in `out/`.
- Images in `docs/images/` are the only handwriting meant to be public. Ask before adding more.
- Don't add features whose purpose is imitating someone else's handwriting or signatures.

## Git workflow
- **A branch per feature.** Every new feature gets its own branch (`feat/web-backend`,
  `feat/glyph-grid`, `fix/...`, `docs/...`). Never work directly on `main`.
- **Small commits.** Commit after every piece that works, with a clear message saying what changed
  and why.
- **Green before every commit.** Run `pytest -q` and `ruff check src tests` first, and for changes under
  `web/` also `npm test`, `npm run lint` and `npm run typecheck` there. Never commit if any of them fails.
- **Check for private data before every commit.** Run `git status` and confirm nothing from `data/`,
  `out/`, `examples/genealogy-lab/job.json`, `make_tree.py` or `tree*` is staged. See the Privacy
  section above.
- **Finish through a Pull Request.** When a feature is done, push the branch and open a PR with
  `gh pr create`: what changed, how to test it locally, and screenshots for anything with a UI.
  Merge into `main` only after Nicu has approved it.

## Next work
See `ROADMAP.md`. The next big piece is v0.2: a FastAPI + React/Vite web app (the owner's stack is
React, Supabase, Vercel, Netlify). Keep the Python package as the engine, with the web app as a thin client.
