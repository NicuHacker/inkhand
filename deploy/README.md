# Deploying inkhand for free, as a private tool with a public face

The public site shows everyone what inkhand is (the landing page, plus a short tour of each page);
only the owner, signed in with a password, can actually write with it. Everything runs on free plans:

| Piece | Where | Why there |
|---|---|---|
| The site (`web/`) | Netlify | static files, free, builds from the repository ([`netlify.toml`](../netlify.toml)) |
| The API (`src/inkhand_api/`) | Render, free web service | runs the Docker image in this folder ([`render.yaml`](../render.yaml)) |
| The handwriting library | a private GitHub repository | Render keeps no files, and the library must never be in this repository or the image |

Netlify forwards `/api/*` to Render ([`web/public/_redirects`](../web/public/_redirects)), so the page and the
API share one address. The sign-in cookie is then a first-party cookie (browsers block third-party ones), and no
CORS is needed.

## How the lock works

With `INKHAND_OWNER_PASSWORD` set ([`owner.py`](../src/inkhand_api/owner.py)), the API answers only
`/api/healthz`, `/api/config` and `/api/session` to visitors; everything else is `401`. Signing in on the site
sets an HttpOnly, Secure, SameSite=Lax cookie holding an HMAC of the password (never the password itself),
valid for 60 days. Changing the password signs every browser out. Wrong passwords are throttled.

## One-time setup

1. **Pack the library** (it stays out of git: `out/` is ignored).

   ```bash
   python scripts/pack_library.py data/lib out/lib.zip
   ```

2. **Store it privately.** Create a *private* GitHub repository (for example `inkhand-hand`) and upload
   `out/lib.zip` to it. Then create a
   [fine-grained token](https://github.com/settings/personal-access-tokens/new) that can read only that
   repository: *Repository access → Only select repositories → inkhand-hand*, *Permissions → Contents →
   Read-only*. Keep the token for step 3; you don't need to save it anywhere else.

3. **The API on Render.** Dashboard → *New → Blueprint* → pick this repository. Render reads `render.yaml`
   and asks for three values:

   | Variable | Value |
   |---|---|
   | `INKHAND_OWNER_PASSWORD` | a long password only you know (it is your sign-in on the site) |
   | `INKHAND_DEMO_LIB_URL` | `https://api.github.com/repos/<you>/inkhand-hand/contents/lib.zip` |
   | `INKHAND_DEMO_LIB_TOKEN` | the token from step 2 |

   When it is live, `https://<service>.onrender.com/api/config` shows `"demo_library": "demo"` and
   `"private": true`. If the service's address is not `inkhand-api.onrender.com`, put the real one in
   `web/public/_redirects`.

4. **The site on Netlify.** *Add new project → Import an existing project* → pick this repository. The
   build settings come from `netlify.toml`; nothing to fill in. Rename the project (for example to
   `inkhand`), and if its address is not `inkhand.netlify.app`, change `INKHAND_CORS_ORIGINS` on Render.

5. Open the site, go to Write and sign in.

## Day to day

- **Sleep.** Render's free service sleeps after 15 idle minutes. The next visit wakes it (about a minute);
  the site shows "Waking inkhand up…" and keeps asking until it answers.
- **Updating your handwriting.** Rebuild `data/lib`, pack it again, replace `lib.zip` in the private
  repository and restart the service on Render (*Manual Deploy → Restart*).
- **Nothing is kept.** Variant switches, uploads and worksheets last until the service sleeps or restarts.
  Switch variants off for good on your own computer, then update the library as above.
- **Token expiry.** When the GitHub token expires the API starts without a library; make a new token and
  replace `INKHAND_DEMO_LIB_TOKEN`.

## Other ways to run it

- [`compose.yml`](compose.yml): the same container on your own computer, with your library mounted.
- [`fly.toml`](fly.toml): Fly.io, with a volume (not free).
