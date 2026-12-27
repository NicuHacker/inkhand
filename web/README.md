# inkhand web

The browser front end for inkhand. **Home** (`/`): what inkhand is, with a slider comparing real handwriting
with inkhand's, how it works and what you can do; it needs no API to show. **Write** (`/write`): type on the left, watch it appear in your handwriting
on the right, then export PNG, JPG or PDF. **Library** (`/library`): every character with all of its
variants on a shared baseline, in your ink colour; switch off variants that came out badly.
**Worksheet** (`/worksheet`): upload a photo of a worksheet page, click the printed lines the API found
(or draw ones it missed), type what goes on them, mark the page's corners and any picture frames, and
download the result as a photo, a flattened scan or an A4 page (JPG, PNG or PDF). React + Vite + TypeScript + Tailwind. It holds no handwriting logic of its
own; every page comes from the inkhand API (`src/inkhand_api`).

## Run it

Two terminals, from the repository root:

```bash
# 1. the API, serving your library as the demo
python -m inkhand_api.main --demo-lib data/lib --demo-editable --reload

# 2. the web app
cd web
npm install
npm run dev            # http://localhost:5173
```

In development the app calls `/api` on its own origin and Vite forwards it to the API on port 8000,
so there is no CORS setup. Point it at another API with `INKHAND_API=http://host:port npm run dev`.

To write with a library built through the API instead of the demo, open
`http://localhost:5173/?library=<library_id>`.

## Scripts

| | |
|---|---|
| `npm run dev` | dev server with hot reload |
| `npm test` | Vitest + Testing Library (jsdom); the API is faked, so no server is needed |
| `npm run lint` | ESLint, including the React Hooks rules |
| `npm run typecheck` | `tsc --noEmit` |
| `npm run build` | typecheck, then a production build into `dist/` |

The free deployment (Netlify + Render, owner-only) is described in [`deploy/README.md`](../deploy/README.md):
there Netlify forwards `/api` to the API, so `VITE_API_BASE` stays empty. Otherwise, for a production build, set `VITE_API_BASE` to the deployed API's origin (and add the site's origin to
the API's `INKHAND_CORS_ORIGINS`). The host must serve `index.html` for every path (an SPA fallback):

- **Vercel:** import the repository with `web` as the root directory; [`vercel.json`](vercel.json) sets the
  build and the fallback. Add `VITE_API_BASE` under Environment Variables.
- **Netlify:** [`netlify.toml`](../netlify.toml) sets the build; [`public/_redirects`](public/_redirects)
  forwards `/api` to the API on Render and is the fallback.

The landing page imports the repository's public images from `../docs/images` (the only handwriting meant
to be public), so the build needs the whole repository, not just `web/`. The dev server is allowed to read
that one folder and nothing else outside `web/`; `data/` stays unreachable.

## How it fits together

```
src/
  api/client.ts         fetch wrapper: typed calls, ApiError, X-Page-* / X-Missing-Chars headers
  api/types.ts          mirrors the API's pydantic models
  hooks/useRender.ts    the live preview: debounced, abortable, no flicker (see below)
  hooks/useLibrary.ts   config + which library to write with (reload() refreshes the counts quietly)
  hooks/useGlyphs.ts    a library's characters + optimistic variant switches (rolled back if refused)
  hooks/useRoute.ts     Home / Write / Library / Worksheet with the History API; ?library= travels along
  hooks/useStoredState  text and style remembered in localStorage (never sent anywhere else)
  components/           TextPanel, StyleControls, Preview, ExportPanel, StatusScreen, ui primitives
  Landing.tsx           Home: hero, before/after slider (components/BeforeAfter.tsx), how it works
  Editor.tsx            Write: one grid, reading order on phones, two columns on wide screens
  LibraryPage.tsx       Library: coverage, filters, search, a card per character (GlyphCard)
  WorksheetPage.tsx     Worksheet: upload, or reopen the page this browser was working on
  components/worksheet/ PhotoCanvas (SVG overlay in photo pixels, draggable corners), SectionsPanel,
                        PagePanel (corners, pictures), OutputPanel (result, preview, download)
  lib/worksheet.ts      the worksheet without React: reducer, geometry, building the fill request
  test/fakeApi.ts       a stand-in for the API behind fetch, used by every test
```

**The live preview** (`useRender`) identifies each request by its serialised inputs. Inputs that
settle for 300 ms are rendered; a newer request aborts the one in flight, so a slow, stale page can
never replace a fresher one. The previous page stays on screen (dimmed) until the new one arrives,
and each page's object URL is freed when it is replaced. Previews render at 100 dpi (~150 ms);
exports at 300 dpi.

Nothing is loaded from third parties: no web fonts, no icon CDN, no analytics.
