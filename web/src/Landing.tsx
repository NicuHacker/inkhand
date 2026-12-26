import type { MouseEvent, ReactNode } from "react";
// The repository's public images (docs/images): the only handwriting meant to be public.
import contactSheet from "../../docs/images/glyph_contact_sheet.png";
import inkMask from "../../docs/images/ink_mask.png";
import realVsGenerated from "../../docs/images/real_vs_generated.jpg";
import renderedSample from "../../docs/images/rendered_sample.jpg";
import { BeforeAfter } from "./components/BeforeAfter";
import { ChevronRightIcon } from "./components/icons";
import { hrefOf, type Route } from "./hooks/useRoute";

/** real_vs_generated.jpg is two labelled panels stacked; these are the panels without their labels. */
const COMPARE = {
  size: { width: 1400, height: 776 },
  real: { top: 44, height: 354 },
  generated: { top: 460, height: 292 },     // ends in the gap before the next paragraph (y 738-763)
};

/** A link into the app: a filled capsule for the main action, or blue text with a chevron. */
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
       className={primary
         ? "inline-flex min-h-11 items-center rounded-full bg-accent px-[22px] py-2.5 text-[17px] font-normal " +
           "text-on-accent transition-[background-color,transform] duration-150 hover:bg-accent-hover active:scale-[0.97]"
         : "group inline-flex min-h-11 items-center gap-0.5 text-[17px] text-link hover:underline underline-offset-4"}>
      {children}
      {!primary && <ChevronRightIcon width={18} height={18} className="transition-transform group-hover:translate-x-0.5" />}
    </a>
  );
}

function SectionHeader({ id, title, intro }: { id: string; title: string; intro: string }) {
  return (
    <div className="mx-auto max-w-3xl text-center">
      <h2 id={id} className="text-[32px] font-semibold leading-[1.125] tracking-[0.004em] text-fg sm:text-[48px]
                             sm:leading-[1.08] sm:tracking-[-0.003em]">{title}</h2>
      <p className="mt-4 text-[19px] leading-[1.42] text-muted sm:text-[21px] sm:leading-[1.38]">{intro}</p>
    </div>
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
    <li className="flex flex-col overflow-hidden rounded-2xl bg-panel">
      {/* The image is pinned inside a 4:3 box, so tall images can't stretch the card. */}
      <div className="relative aspect-[4/3] overflow-hidden bg-white">
        <img src={image} alt={alt} loading="lazy" decoding="async"
             className={`absolute inset-0 size-full ${fit === "top" ? "object-cover object-top" : "object-contain p-3"}`} />
      </div>
      <div className="flex-1 p-6 sm:p-7">
        <p className="text-sm font-semibold text-muted">Step {n}</p>
        <h3 className="mt-1 text-[21px] font-semibold leading-[1.19] tracking-[0.011em] text-fg">{title}</h3>
        <p className="mt-2 text-[17px] leading-[1.47] text-muted">{children}</p>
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
    <div className="flex flex-col rounded-2xl bg-page-alt p-7 sm:p-9">
      <h3 className="text-[24px] font-semibold leading-[1.17] tracking-[0.009em] text-fg sm:text-[28px]">{title}</h3>
      <p className="mt-3 flex-1 text-[17px] leading-[1.47] text-muted">{children}</p>
      {to && (
        <div className="mt-4">
          <AppLink to={to} onNavigate={onNavigate}>Open {title}</AppLink>
        </div>
      )}
    </div>
  );
}

function Reason({ lead, children }: { lead: string; children: ReactNode }) {
  return (
    <li className="rounded-2xl bg-panel p-7 text-[17px] leading-[1.47] text-muted">
      <span className="font-semibold text-fg">{lead}</span> {children}
    </li>
  );
}

const SECTION = "px-4 py-20 sm:px-6 sm:py-28 lg:py-32";

/** The front page: what inkhand is, the real-vs-generated comparison, how it works, and the way in. */
export function Landing({ onNavigate }: { onNavigate: (route: Route) => void }) {
  return (
    <div>
      <section className="bg-page px-4 pb-20 pt-16 sm:px-6 sm:pb-28 sm:pt-24">
        <div className="mx-auto max-w-[980px] text-center">
          <p className="text-[21px] font-semibold tracking-[0.011em] text-muted sm:text-[24px]">inkhand</p>
          <h1 className="mt-2 text-[44px] font-semibold leading-[1.08] tracking-[-0.003em] text-fg sm:text-[64px]
                         sm:leading-[1.0625] sm:tracking-[-0.009em] lg:text-[80px] lg:leading-[1.05] lg:tracking-[-0.015em]">
            Your own handwriting, from a few phone photos.
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-[19px] leading-[1.42] text-muted sm:text-[21px] sm:leading-[1.38]">
            inkhand cuts the real letters out of a photo of your handwriting, keeps several versions of each one,
            and writes anything you type with them.
            <span className="mt-1 block text-fg">No font file. No machine learning.</span>
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-x-8 gap-y-3">
            <AppLink to="write" onNavigate={onNavigate} primary>Start writing</AppLink>
            <AppLink to="worksheet" onNavigate={onNavigate}>Fill in a worksheet</AppLink>
          </div>
        </div>
        <div className="mx-auto mt-14 max-w-5xl sm:mt-16">
          <BeforeAfter src={realVsGenerated} size={COMPARE.size} before={COMPARE.real} after={COMPARE.generated}
                       beforeLabel="Written by hand" afterLabel="Written by inkhand"
                       beforeAlt="A paragraph written by hand on a notebook page, photographed with a phone"
                       afterAlt="The same paragraph written by inkhand from that writer's glyphs" />
          <p className="mt-4 text-center text-sm text-muted">
            Drag to compare a paragraph written by hand with the same paragraph written by inkhand.
          </p>
        </div>
      </section>

      <section aria-labelledby="how" className={`bg-page-alt ${SECTION}`}>
        <SectionHeader id="how" title="How it works" intro="One photographed sheet in, pages of handwriting out." />
        <ol className="mx-auto mt-12 grid max-w-6xl gap-5 sm:mt-16 md:grid-cols-3">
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

      <section aria-labelledby="what" className={`bg-page ${SECTION}`}>
        <SectionHeader id="what" title="What you can do" intro="Three tools, one handwriting library behind them." />
        <div className="mx-auto mt-12 grid max-w-[980px] gap-5 sm:mt-16 md:grid-cols-2">
          <Feature title="Write" to="write" onNavigate={onNavigate}>
            Type on the left and watch it appear in the handwriting on the right. Pick the ink, paper, page size,
            letter size and spacing, then download a PNG, JPG or a PDF of every page at 300 dpi, or have it
            written straight onto a photo of your own sheet of paper.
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

      <section aria-labelledby="why" className={`bg-page-alt ${SECTION}`}>
        <SectionHeader id="why" title="Why it looks handwritten"
                       intro="Real handwriting is never the same twice. inkhand keeps it that way." />
        <ul className="mx-auto mt-12 grid max-w-[980px] gap-5 sm:mt-16 md:grid-cols-2">
          <Reason lead="Glyphs, not a font.">
            A font has one shape per letter; real handwriting has several. Keeping every version, and never
            repeating one back to back, removes the copy-paste look that handwriting fonts give away.
          </Reason>
          <Reason lead="Soft ink, not vector outlines.">
            Each letter keeps the pen's pressure and texture straight from the photo.
          </Reason>
          <Reason lead="No machine learning, on purpose.">
            One photographed sheet is enough, it runs on a laptop in seconds, and every step can be inspected.
          </Reason>
          <Reason lead="Sized by line spacing.">
            The same library writes at any size and fits any ruled paper.
          </Reason>
        </ul>
        <div className="mt-14 flex justify-center">
          <AppLink to="write" onNavigate={onNavigate} primary>Try it with the demo library</AppLink>
        </div>
      </section>
    </div>
  );
}
