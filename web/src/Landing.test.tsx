import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import App from "./App";
import { BeforeAfter } from "./components/BeforeAfter";
import { routeOf } from "./hooks/useRoute";
import { fakeApi, unreachableApi } from "./test/fakeApi";

describe("Landing page", () => {
  it("is the front page, and needs no API to show", async () => {
    unreachableApi();
    render(<App />);
    expect(screen.getByRole("heading", { name: "Your own handwriting, from a few phone photos." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "How it works" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /written by hand on a notebook page/ })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /written by inkhand from that writer's glyphs/ })).toBeInTheDocument();
    expect(screen.queryByText(/isn't running/)).not.toBeInTheDocument();
    expect(document.title).toBe("inkhand · your handwriting, from a few photos");
  });

  it("leads into the app, and the logo leads back", async () => {
    const user = userEvent.setup();
    fakeApi();
    render(<App />);
    await user.click(screen.getByRole("link", { name: "Start writing →" }));
    expect(window.location.pathname).toBe("/write");
    expect(await screen.findByRole("textbox", { name: /Text to write by hand/ })).toBeInTheDocument();
    expect(document.title).toBe("Write · inkhand");

    await user.click(screen.getByRole("link", { name: "inkhand" }));
    expect(window.location.pathname).toBe("/");
    expect(screen.getByRole("link", { name: "Fill in a worksheet" })).toHaveAttribute("href", "/worksheet");
  });

  it("shows the library badge in the app, not on the front page", async () => {
    fakeApi();
    render(<App />);
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    window.history.pushState(null, "", "/library");
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(await screen.findByText(/Demo library/)).toBeInTheDocument();
  });
});

describe("routeOf", () => {
  it("maps paths to pages, with the front page as the fallback", () => {
    expect(["/", "/write", "/write/", "/library", "/worksheet", "/nope"].map(routeOf))
      .toEqual(["home", "write", "write", "library", "worksheet", "home"]);
  });
});

describe("BeforeAfter", () => {
  const props = {
    src: "/img.jpg", size: { width: 1400, height: 776 }, before: { top: 44, height: 354 }, after: { top: 460, height: 316 },
    beforeLabel: "Written by hand", afterLabel: "Written by inkhand", beforeAlt: "real", afterAlt: "generated",
  };

  it("shows each panel of the source image, and moves the divider with the slider", () => {
    render(<BeforeAfter {...props} />);
    const real = screen.getByRole("img", { name: "real" });
    const generated = screen.getByRole("img", { name: "generated" });
    const y = (el: HTMLElement) => parseFloat(el.style.backgroundPosition.split(" ")[1]!);
    expect(y(real)).toBeCloseTo((44 / (776 - 354)) * 100, 3);                        // the top panel
    expect(y(generated)).toBe(100);                                                  // the bottom panel
    expect(real.style.aspectRatio).toBe("1400 / 354");

    const slider = screen.getByRole("slider", { name: /Written by hand on the left, Written by inkhand on the right/ });
    const hiddenRight = () => real.parentElement!.style.clipPath.match(/(\d+)%/)?.[1];   // jsdom adds "px" to the zeros
    expect(hiddenRight()).toBe("50");
    fireEvent.change(slider, { target: { value: "80" } });
    expect(hiddenRight()).toBe("20");
    expect(slider).toHaveAttribute("aria-valuetext", "80% written by hand");
  });
});
