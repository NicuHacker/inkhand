import { useId, useState, type FormEvent } from "react";
import editorShot from "../../../docs/images/web_editor.jpg";
import paperShot from "../../../docs/images/web_export_paper.jpg";
import libraryShot from "../../../docs/images/web_library.jpg";
import { ApiError, signIn } from "../api/client";
import type { Route } from "../hooks/useRoute";
import { Spinner } from "./icons";
import { Button, FIELD } from "./ui";

/** What each page does, for visitors of the public site, who can't use it. */
const TOUR: Record<Exclude<Route, "home">, { title: string; text: string; image: string; alt: string }> = {
  write: {
    title: "Write",
    text: "Type on the left and the page on the right fills with handwriting as you go. Choose the ink, paper, " +
          "page size and spacing, then download every page as a PNG, a JPG or a 300 dpi PDF, or have it " +
          "written onto a photo of a real sheet of paper.",
    image: editorShot,
    alt: "The Write page: the text and the page settings on the left, the handwritten page on the right",
  },
  library: {
    title: "Library",
    text: "Every character cut from the alphabet sheet, with all of its versions. A version that came out " +
          "badly is switched off with one click and never used again.",
    image: libraryShot,
    alt: "The Library page: a grid of handwritten letters, each with its versions",
  },
  worksheet: {
    title: "Worksheet",
    text: "Upload a photo of a worksheet, click its printed lines and type the answers. The writing follows " +
          "the page's tilt and shadows, and comes back as a photo, a flat scan or an A4 page to print.",
    image: paperShot,
    alt: "Writing onto a photo of a sheet of paper, from the export panel",
  },
};

function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const id = useId();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(password);
      onSignedIn();
    } catch (err) {
      setError(err instanceof ApiError && err.status !== 0 ? err.message : "Can't reach inkhand right now. Try again in a minute.");
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="rounded-2xl bg-panel p-6 shadow-sm sm:p-7">
      <h3 className="text-[17px] font-semibold text-fg">Owner Sign-In</h3>
      <label htmlFor={id} className="mt-3 block text-[13px] text-muted">Password</label>
      <div className="mt-1.5 flex flex-col gap-3 sm:flex-row">
        <input id={id} type="password" autoComplete="current-password" required value={password}
               onChange={(e) => setPassword(e.target.value)} className={`${FIELD} min-h-9 flex-1`} />
        <Button type="submit" variant="primary" disabled={busy || !password}>
          {busy && <Spinner />} Sign In
        </Button>
      </div>
      {error && <p role="alert" className="mt-3 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}
    </form>
  );
}

/** Shown instead of a page when the API is private and this browser is not signed in. */
export function PrivateScreen({ route, onSignedIn }: { route: Exclude<Route, "home">; onSignedIn: () => void }) {
  const page = TOUR[route];
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <section className="rounded-2xl bg-panel p-6 shadow-sm sm:p-8">
        <h2 className="text-[28px] font-semibold leading-tight tracking-[0.007em] text-fg">A private tool</h2>
        <p className="mt-3 text-[17px] leading-[1.47] text-muted">
          inkhand writes in its owner's handwriting, so only its owner can use it. This is what the{" "}
          <span className="text-fg">{page.title}</span> page does.
        </p>
        <figure className="mt-6">
          <img src={page.image} alt={page.alt} decoding="async"
               className="w-full rounded-xl border border-line/60" />
          <figcaption className="mt-3 text-[15px] leading-[1.47] text-muted">{page.text}</figcaption>
        </figure>
      </section>
      <SignIn onSignedIn={onSignedIn} />
    </div>
  );
}
