import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import App from "./App";
import { sortChars } from "./LibraryPage";
import { fakeApi } from "./test/fakeApi";

function openLibrary() {
  window.history.pushState(null, "", "/library");
  render(<App />);
}

const card = (char: string) => screen.getByRole("group", { name: `Variants of “${char}”` }).closest("li")!;
const tile = (char: string, n: number) => screen.getByRole("button", { name: new RegExp(`^“${char}” variant ${n},`) });

describe("Library page", () => {
  it("shows every character with all its variants, drawn in the editor's ink", async () => {
    localStorage.setItem("inkhand.style", JSON.stringify({ ink: "#a3262a" }));
    fakeApi();
    openLibrary();
    expect(await screen.findByText(/variants in use/)).toHaveTextContent("6 characters · 16 of 16 variants in use");
    expect(within(screen.getByRole("list", { name: "Characters" })).getAllByRole("listitem")).toHaveLength(6);
    expect(within(card("a")).getAllByRole("button")).toHaveLength(3);
    expect(within(card("a")).getByText(/U\+0061 · 3\/3 on/)).toBeInTheDocument();
    const img = card("a").querySelector("img")!;
    expect(img.getAttribute("src")).toBe("/api/libraries/demo/glyphs/u0061_0.png?ink=a3262a");
  });

  it("switches a variant off and on, and refreshes the library's counts", async () => {
    const user = userEvent.setup();
    const { patches, fetchMock } = fakeApi();
    openLibrary();
    await screen.findByText(/variants in use/);
    const libraryLoads = () => fetchMock.mock.calls.filter(([u]) => String(u).endsWith("/api/libraries/demo")).length;
    const before = libraryLoads();

    await user.click(tile("a", 2));
    expect(tile("a", 2)).toHaveAttribute("aria-pressed", "false");
    expect(within(card("a")).getByText(/2\/3 on/)).toBeInTheDocument();
    await waitFor(() => expect(patches).toEqual([{ id: "u0061_1", enabled: false }]));
    await waitFor(() => expect(libraryLoads()).toBeGreaterThan(before));

    await user.click(tile("a", 2));
    await waitFor(() => expect(patches.at(-1)).toEqual({ id: "u0061_1", enabled: true }));
    expect(tile("a", 2)).toHaveAttribute("aria-pressed", "true");
  });

  it("puts a variant back if the API refuses the change", async () => {
    const user = userEvent.setup();
    fakeApi({ patchReply: () => ({ status: 403, detail: "The demo library is read-only here." }) });
    openLibrary();
    await screen.findByText(/variants in use/);
    await user.click(tile("B", 1));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save that change: The demo library is read-only here.");
    expect(tile("B", 1)).toHaveAttribute("aria-pressed", "true");
  });

  it("warns when every variant of a character is off, and can turn them all back on", async () => {
    const user = userEvent.setup();
    const { patches } = fakeApi();
    openLibrary();
    await screen.findByText(/variants in use/);
    await user.click(tile("B", 1));
    await user.click(tile("B", 2));
    expect(within(card("B")).getByText(/Every variant is off, so “B” won't be written/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Turn all 2 back on" }));
    await waitFor(() => expect(tile("B", 1)).toHaveAttribute("aria-pressed", "true"));
    expect(patches.slice(-2).map((p) => p.enabled)).toEqual([true, true]);
    expect(screen.queryByRole("button", { name: /back on/ })).not.toBeInTheDocument();
  });

  it("is read-only for the demo library unless the API allows editing", async () => {
    fakeApi({ config: { demo_editable: false } });
    openLibrary();
    expect(await screen.findByText(/This is the demo library, which is read-only here/)).toBeInTheDocument();
    expect(tile("a", 1)).toBeDisabled();
  });

  it("filters by kind and finds typed characters", async () => {
    const user = userEvent.setup();
    fakeApi();
    openLibrary();
    await screen.findByText(/variants in use/);
    const list = () => screen.getByRole("list", { name: "Characters" });

    await user.click(screen.getByRole("radio", { name: "Digits" }));
    expect(within(list()).getAllByRole("listitem")).toHaveLength(1);
    await user.click(screen.getByRole("radio", { name: "Punctuation" }));
    expect(within(list()).getAllByRole("listitem")).toHaveLength(2);

    await user.type(screen.getByRole("searchbox", { name: "Find characters" }), "!ă");
    const found = within(list()).getAllByRole("listitem").map((li) => li.querySelector(".font-serif")?.textContent);
    expect(found).toEqual(["!", "ă"]);

    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "ж");
    expect(screen.getByText("None of “ж” is in this library.")).toBeInTheDocument();
  });
});

describe("sortChars", () => {
  it("orders letters the Romanian way, then digits, then punctuation", () => {
    const chars = ["!", "ț", "b", "1", "B", "ă", "a", "Ș", "s", "S", "t", "â", ",", "A", "z", "ș"]
      .map((char) => ({ char, codepoint: "", variants: [] }));
    expect(sortChars(chars).map((c) => c.char).join("")).toBe("AaăâBbSsȘștțz1,!");
  });
});

describe("Moving between pages", () => {
  it("goes from Write to Library and back with the browser's back button", async () => {
    const user = userEvent.setup();
    fakeApi();
    window.history.pushState(null, "", "/write");
    render(<App />);
    await screen.findByRole("textbox", { name: /Text to write by hand/ });
    expect(screen.getByRole("link", { name: "Write" })).toHaveAttribute("aria-current", "page");

    await user.click(screen.getByRole("link", { name: "Library" }));
    expect(await screen.findByText(/variants in use/)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/library");

    window.history.back();
    expect(await screen.findByRole("textbox", { name: /Text to write by hand/ })).toBeInTheDocument();
  });

  it("keeps ?library=<id> in the links", async () => {
    window.history.pushState(null, "", "/write?library=" + "a".repeat(32));
    fakeApi();
    render(<App />);
    await screen.findByRole("textbox", { name: /Text to write by hand/ });
    expect(screen.getByRole("link", { name: "Library" })).toHaveAttribute("href", `/library?library=${"a".repeat(32)}`);
  });
});
