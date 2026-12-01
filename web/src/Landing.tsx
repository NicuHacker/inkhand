import type { MouseEvent, ReactNode } from "react";
// The repository's public images (docs/images): the only handwriting meant to be public.
import contactSheet from "../../docs/images/glyph_contact_sheet.png";
import inkMask from "../../docs/images/ink_mask.png";
import realVsGenerated from "../../docs/images/real_vs_generated.jpg";
import renderedSample from "../../docs/images/rendered_sample.jpg";
import { BeforeAfter } from "./components/BeforeAfter";
import { hrefOf, type Route } from "./hooks/useRoute";

/** real_vs_generated.jpg is two labelled panels stacked; these are the panels without their labels. */
const COMPARE = {
  size: { width: 1400, height: 776 },
  real: { top: 44, height: 354 },
  generated: { top: 460, height: 292 },     // ends in the gap before the next paragraph (y 738-763)
};

function AppLink({ to, onNavigate, primary = false, children }: {
  to: Route;
  onNavigate: (route: Route) => void;
  primary?: boolean;
  children: ReactNode;
}) {
  const onClick = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(to);
  };
  return (
    <a href={hrefOf(to)} onClick={onClick}
       className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium transition ${primary
         ? "bg-accent text-panel shadow-sm hover:opacity-90" : "border border-line bg-panel text-fg hover:bg-desk/70"}`}>
      {children}
    </a>
  );
}

function Step({ n, title, image, alt, fit = "contain", children }: {
  n: number;
  title: string;
  image: string;
  alt: string;
  fit?: "contain" | "top";
  children: ReactNode;
}) {
  return (
    <li className="flex flex-col overflow-hidden rounded-xl border border-line bg-panel shadow-sm">
      {/* The image is pinned inside a 4:3 box, so tall images can't stretch the card. */}
      <div className="relative aspect-[4/3] overflow-hidden bg-white">
        <img src={image} alt={alt} loading="lazy" decoding="async"
             className={`absolute inset-0 size-full ${fit === "top" ? "object-cover object-top" : "object-contain p-2"}`} />
      </div>
      <div className="flex-1 p-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-accent">Step {n}</p>
        <h3 className="mt-1 font-serif text-lg text-fg">{title}</h3>
        <p className="mt-1.5 text-sm leading-relaxed text-muted">{children}</p>
      </div>
    </li>
  );
}

function Feature({ title, to, onNavigate, children }: {
  title: string;
  to?: Route;
  onNavigate: (route: Route) => void;
  children: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-line bg-panel p-5 shadow-sm">
      <h3 className="font-serif text-lg text-fg">{title}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-muted">{children}</p>
      {to && (
        <a href={hrefOf(to)} className="mt-3 inline-block text-sm font-medium text-accent hover:underline"
           onClick={(e) => {
             if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
             e.preventDefault();
             onNavigate(to);
           }}>
          Open {title.toLowerCase()} →
        </a>
      )}
    </div>
  );
}

/** The front page: what inkhand is, the real-vs-generated comparison, how it works, and the way in. */
export function Landing({ onNavigate }: { onNavigate: (route: Route) => void }) {
  return (
    <div className="space-y-20 pb-6">
      <section>
        <div className="max-w-3xl">
          <h2 className="font-serif text-4xl leading-tight text-fg sm:text-5xl">
            Your own handwriting, from a few phone photos.
          </h2>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
            inkhand cuts the real letters out of a photo of your handwriting, keeps several versions of each one,
            and writes anything you type with them, never the same letter twice in a row.
          </p>
          <p className="mt-3 text-sm font-medium text-fg">No font file. No machine learning.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <AppLink to="write" onNavigate={onNavigate} primary>Start writing →</AppLink>
            <AppLink to="worksheet" onNavigate={onNavigate}>Fill in a worksheet</AppLink>
          </div>
        </div>
        <div className="mx-auto mt-12 max-w-5xl">
          <BeforeAfter src={realVsGenerated} size={COMPARE.size} before={COMPARE.real} after={COMPARE.generated}
                       beforeLabel="Written by hand" afterLabel="Written by inkhand"
                       beforeAlt="A paragraph written by hand on a notebook page, photographed with a phone"
                       afterAlt="The same paragraph written by inkhand from that writer's glyphs" />
          <p className="mt-3 text-center text-sm text-muted">
            Drag to compare a paragraph written by hand with the same paragraph written by inkhand.
          </p>
        </div>
      </section>

      <section aria-labelledby="how">
        <h2 id="how" className="font-serif text-3xl text-fg">How it works</h2>
        <ol className="mt-6 grid gap-5 md:grid-cols-3">
          <Step n={1} title="Photograph an alphabet sheet" image={inkMask}
                alt="The ink of an alphabet sheet, separated from paper, lighting and notebook rules">
            Write each character a few times on a notebook page and take a photo. The paper, the lighting and the
            blue rules are removed; the pressure of the pen stays.
          </Step>
          <Step n={2} title="Every letter, several times" image={contactSheet} fit="top"
                alt="Every extracted variant of every character, lined up on its baseline">
            Each character is cut out in all its versions and set on its baseline. Missing ones, like ș and ț,
            are built from the writer's own strokes.
          </Step>
          <Step n={3} title="Write anything" image={renderedSample}
                alt="New text written in the same handwriting on a ruled page">
            Type, and every letter is a randomly chosen version with a little wander in size, slant, pressure
            and baseline, laid down like a ballpoint.
          </Step>
        </ol>
      </section>

      <section aria-labelledby="what" className="space-y-6">
        <h2 id="what" className="font-serif text-3xl text-fg">What you can do</h2>
        <div className="grid gap-5 md:grid-cols-2">
          <Feature title="Write" to="write" onNavigate={onNavigate}>
            Type on the left and watch it appear in the handwriting on the right. Pick the ink, paper, page size,
            letter size and spacing, then download a PNG, JPG or a PDF of every page at 300 dpi.
          </Feature>
          <Feature title="Library" to="library" onNavigate={onNavigate}>
            See every character with all of its versions. Switch off the ones that came out badly and they are
            never used again.
          </Feature>
          <Feature title="Worksheet" to="worksheet" onNavigate={onNavigate}>
            Upload a photo of a worksheet, click the printed lines and type. The writing follows the page's tilt
            and shadows, and you can download it as a photo, a flat scan or an A4 page ready to print.
          </Feature>
          <Feature title="Private by design" onNavigate={onNavigate}>
            Your handwriting is personal. Uploads are stored without their metadata under random ids, deleted after
            a week, and the page loads nothing from third parties: no fonts, no trackers.
          </Feature>
        </div>
      </section>

      <section aria-labelledby="why" className="rounded-2xl border border-line bg-panel p-6 shadow-sm sm:p-8">
        <h2 id="why" className="font-serif text-2xl text-fg">Why it looks handwritten</h2>
        <ul className="mt-4 grid gap-x-8 gap-y-4 text-sm leading-relaxed text-muted md:grid-cols-2">
          <li><span className="font-semibold text-fg">Glyphs, not a font.</span> A font has one shape per letter; real
            handwriting has several. Keeping every version, and never repeating one back to back, removes the
            copy-paste look that handwriting fonts give away.</li>
          <li><span className="font-semibold text-fg">Soft ink, not vector outlines.</span> Each letter keeps the pen's
            pressure and texture straight from the photo.</li>
          <li><span className="font-semibold text-fg">No machine learning, on purpose.</span> One photographed sheet is
            enough, it runs on a laptop in seconds, and every step can be inspected.</li>
          <li><span className="font-semibold text-fg">Sized by line spacing.</span> The same library writes at any size
            and fits any ruled paper.</li>
        </ul>
        <div className="mt-6">
          <AppLink to="write" onNavigate={onNavigate} primary>Try it with the demo library →</AppLink>
        </div>
      </section>
    </div>
  );
}
