import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import * as download from "./lib/download";
import { readPhotoText } from "./lib/ocr";
import { PASSWORD, WORKSHEET, fakeApi, unreachableApi } from "./test/fakeApi";

vi.mock("./lib/ocr", () => ({ readPhotoText: vi.fn() }));   // the real reader needs WebAssembly and workers

const lastRender = (renders: { text: string }[]) => renders.at(-1);

describe("Write page", () => {
  beforeEach(() => window.history.pushState(null, "", "/write"));   // the editor's page; "/" is the landing page

  it("loads the demo library and shows a live preview of the sample text", async () => {
    const { renders } = fakeApi();
    render(<App />);
    expect(await screen.findByText(/Demo library/)).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /Handwritten page 1 of 1/ })).toHaveAttribute("src", "blob:test/1");
    expect(lastRender(renders)?.text).toMatch(/^Dragă jurnalule/);
    expect(screen.getByText("Up to date")).toBeInTheDocument();
  });

  it("re-renders what you type, and remembers it", async () => {
    const user = userEvent.setup();
    const { renders } = fakeApi();
    render(<App />);
    const box = await screen.findByRole("textbox", { name: /Text to write by hand/ });
    await user.clear(box);
    await user.type(box, "Bună ziua");
    await waitFor(() => expect(lastRender(renders)?.text).toBe("Bună ziua"));
    expect(JSON.parse(localStorage.getItem("inkhand.text") ?? "null")).toBe("Bună ziua");
  });

  it("sends style changes with the render", async () => {
    const user = userEvent.setup();
    const { renders } = fakeApi();
    render(<App />);
    await screen.findByRole("img");
    await user.click(screen.getByRole("radio", { name: "Red" }));
    await user.click(screen.getByRole("radio", { name: "Blank" }));
    await waitFor(() => expect(renders.at(-1)?.style).toMatchObject({ ink: "#a3262a", paper: "blank" }));
    await user.click(screen.getByRole("button", { name: /New variation/ }));
    await waitFor(() => expect(renders.at(-1)?.style.seed).not.toBe(1));
  });

  it("warns about characters the library cannot write", async () => {
    fakeApi({ renderReply: () => ({ missing: "U+0436,U+2713" }) });
    render(<App />);
    const note = await screen.findByText(/has no/);
    expect(within(note).getByText("ж ✓")).toBeInTheDocument();
  });

  it("pages through long text", async () => {
    const user = userEvent.setup();
    const { renders } = fakeApi({ renderReply: (req) => ({ pageCount: 3, pageIndex: Math.min(req.page, 2) }) });
    render(<App />);
    expect(await screen.findByText("1 / 3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("2 / 3")).toBeInTheDocument();          // the counter answers at once
    await waitFor(() => expect(renders.at(-1)?.page).toBe(1));             // the request follows the debounce
    expect(screen.getByRole("button", { name: /PNG, this page/ })).toHaveTextContent("page 2");
  });

  it("adds up quick clicks on the page arrows", async () => {
    const user = userEvent.setup();
    const { renders } = fakeApi({ renderReply: (req) => ({ pageCount: 4, pageIndex: Math.min(req.page, 3) }) });
    render(<App />);
    expect(await screen.findByText("1 / 4")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    await user.click(screen.getByRole("button", { name: "Next page" }));     // before the first page arrives
    expect(screen.getByText("3 / 4")).toBeInTheDocument();
    await waitFor(() => expect(renders.at(-1)?.page).toBe(2));
    expect(await screen.findByRole("img", { name: /page 3 of 4/ })).toBeInTheDocument();
  });

  it("exports a 300 dpi PDF of every page", async () => {
    const user = userEvent.setup();
    const saved = vi.spyOn(download, "downloadBlob").mockImplementation(() => {});
    const { renders } = fakeApi();
    render(<App />);
    await screen.findByRole("img");
    await user.click(screen.getByRole("button", { name: /Download PDF/ }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(saved.mock.calls[0]?.[1]).toBe("inkhand.pdf");
    expect(renders.at(-1)).toMatchObject({ format: "pdf", style: { dpi: 300 } });
  });

  it("writes the text on a photo of a blank sheet, then forgets the photo", async () => {
    const user = userEvent.setup();
    const saved = vi.spyOn(download, "downloadBlob").mockImplementation(() => {});
    const sheet = [[60, 40], [440, 55], [430, 610], [50, 595]] as [number, number][];
    const { writes, worksheetCalls } = fakeApi({ worksheet: { ...WORKSHEET, lines: [], sheet } });
    render(<App />);
    await screen.findByRole("img");
    await user.upload(screen.getByLabelText(/Choose a photo of a blank sheet/), new File(["x"], "foaie.jpg",
                      { type: "image/jpeg" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(saved.mock.calls[0]?.[1]).toBe("inkhand-paper.jpg");
    expect(writes[0]).toMatchObject({ library_id: "demo", page_quad: null, format: "jpeg" });
    expect(writes[0]?.text).toMatch(/^Dragă jurnalule/);
    await waitFor(() => expect(worksheetCalls.at(-1)?.method).toBe("DELETE"));
    expect(screen.queryByText(/edges of the sheet/)).not.toBeInTheDocument();
  });

  it("says so when the sheet's edges are not found, and shows the API's errors", async () => {
    const user = userEvent.setup();
    vi.spyOn(download, "downloadBlob").mockImplementation(() => {});
    let fits = true;
    fakeApi({ writeReply: () => (fits ? {} : { status: 422, detail: "The text does not fit on one sheet." }) });
    render(<App />);
    await screen.findByRole("img");
    const input = screen.getByLabelText(/Choose a photo of a blank sheet/);
    await user.upload(input, new File(["x"], "foaie.jpg", { type: "image/jpeg" }));
    expect(await screen.findByText(/edges of the sheet weren.t found/)).toBeInTheDocument();
    fits = false;
    await user.upload(input, new File(["x"], "foaie.jpg", { type: "image/jpeg" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The text does not fit on one sheet.");
  });

  it("reads the text in a photo into the box, replacing the sample", async () => {
    const user = userEvent.setup();
    vi.mocked(readPhotoText).mockImplementationOnce(async (_photo, onProgress) => {
      onProgress?.({ stage: "reading", progress: 0.5 });
      return "Studiază sursele A-D.";
    });
    const { renders } = fakeApi();
    render(<App />);
    await screen.findByRole("img");
    await user.upload(screen.getByLabelText(/Choose a photo to read the text from/), new File(["x"], "sarcina.jpg",
                      { type: "image/jpeg" }));
    await waitFor(() => expect(lastRender(renders)?.text).toBe("Studiază sursele A-D."));
    expect(screen.getByRole("textbox", { name: /Text to write by hand/ })).toHaveValue("Studiază sursele A-D.");
  });

  it("adds what it reads to your own text, and says when a photo has none", async () => {
    const user = userEvent.setup();
    vi.mocked(readPhotoText).mockResolvedValueOnce("Al doilea.").mockResolvedValueOnce("");
    fakeApi();
    render(<App />);
    const box = await screen.findByRole("textbox", { name: /Text to write by hand/ });
    await user.clear(box);
    await user.type(box, "Primul.");
    const input = screen.getByLabelText(/Choose a photo to read the text from/);
    await user.upload(input, new File(["x"], "a.jpg", { type: "image/jpeg" }));
    await waitFor(() => expect(box).toHaveValue("Primul.\n\nAl doilea."));
    await user.upload(input, new File(["x"], "b.jpg", { type: "image/jpeg" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/No text was found/);
    expect(box).toHaveValue("Primul.\n\nAl doilea.");
  });

  it("pauses and explains when the text is over the limit", async () => {
    const user = userEvent.setup();
    const { renders } = fakeApi({ config: { max_text_chars: 10 } });
    render(<App />);
    const box = await screen.findByRole("textbox", { name: /Text to write by hand/ });
    await user.clear(box);
    await user.type(box, "short");
    await waitFor(() => expect(lastRender(renders)?.text).toBe("short"));
    const count = renders.length;
    await user.type(box, " but now too long");
    expect(await screen.findByText(/Too long to write/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download PDF/ })).toBeDisabled();
    await new Promise((r) => setTimeout(r, 400));
    expect(renders).toHaveLength(count);
  });

  it("explains how to start the API when it isn't running", async () => {
    unreachableApi();
    render(<App />);
    expect(await screen.findByText("The inkhand API isn't running")).toBeInTheDocument();
    expect(screen.getByText(/python -m inkhand_api.main --demo-lib data\/lib/)).toBeInTheDocument();
  });

  it("says so when there is no library to write with", async () => {
    fakeApi({ config: { demo_library: null } });
    render(<App />);
    expect(await screen.findByText("No handwriting library yet")).toBeInTheDocument();
  });

  it("says which setting to fix when the hosted server has no library", async () => {
    fakeApi({ locked: false, config: { demo_library: null, library_problem: "HTTP 401 from the library URL" } });
    render(<App />);
    expect(await screen.findByText("The handwriting library didn't load")).toBeInTheDocument();
    expect(screen.getByText("HTTP 401 from the library URL")).toBeInTheDocument();
  });

  it("waits for a sleeping server to wake up", async () => {
    const { renders } = fakeApi({ waking: { times: 2, status: 504 } });
    render(<App />);
    expect(await screen.findByText("Waking inkhand up…")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: /Handwritten page 1 of 1/ }, { timeout: 4000 })).toBeInTheDocument();
    expect(renders.length).toBeGreaterThan(0);
  });
});

describe("Private site", () => {
  beforeEach(() => window.history.pushState(null, "", "/write"));

  const asked = (fetchMock: ReturnType<typeof fakeApi>["fetchMock"], part: string) =>
    fetchMock.mock.calls.some(([url]) => String(url).includes(part));

  it("shows visitors what a page does and asks for nothing they can't see", async () => {
    const { fetchMock, renders } = fakeApi({ locked: true });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "A private tool" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /The Write page/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    expect(asked(fetchMock, "/api/libraries/")).toBe(false);
    expect(renders).toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Sign Out" })).not.toBeInTheDocument();
  });

  it("shows each page's own tour", async () => {
    window.history.pushState(null, "", "/library");
    fakeApi({ locked: true });
    render(<App />);
    expect(await screen.findByRole("img", { name: /The Library page/ })).toBeInTheDocument();
  });

  it("opens for the right password, says so for a wrong one, and locks again on sign-out", async () => {
    const user = userEvent.setup();
    const { signIns } = fakeApi({ locked: true });
    render(<App />);
    const field = await screen.findByLabelText("Password");
    await user.type(field, "a guess");
    await user.click(screen.getByRole("button", { name: "Sign In" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That password is not right.");

    await user.clear(field);
    await user.type(field, PASSWORD);
    await user.click(screen.getByRole("button", { name: "Sign In" }));
    expect(await screen.findByRole("img", { name: /Handwritten page 1 of 1/ })).toBeInTheDocument();
    expect(signIns).toEqual(["a guess", PASSWORD]);

    await user.click(screen.getAllByRole("button", { name: "Sign Out" })[0]!);
    expect(await screen.findByRole("heading", { name: "A private tool" })).toBeInTheDocument();
  });

  it("goes straight to the page when this browser is already signed in", async () => {
    fakeApi({ locked: false });
    render(<App />);
    expect(await screen.findByRole("img", { name: /Handwritten page 1 of 1/ })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Sign Out" }).length).toBeGreaterThan(0);
  });
});
