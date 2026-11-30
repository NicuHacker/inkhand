import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { describeFit } from "./components/worksheet/OutputPanel";
import * as download from "./lib/download";
import { DEFAULT_OUTPUT, newLayout, STORAGE_KEY } from "./lib/worksheet";
import { fakeApi, WORKSHEET } from "./test/fakeApi";

const photo = () => new File(["fake photo"], "page.jpg", { type: "image/jpeg" });

function openWorksheet() {
  window.history.pushState(null, "", "/worksheet");
  render(<App />);
}

/** Upload a photo through the upload card and wait for the editor. */
async function uploaded(user: ReturnType<typeof userEvent.setup>) {
  await user.upload(await screen.findByLabelText(/Choose a photo of the page/), photo());
  await screen.findByText(/3 printed lines found/);
}

/** The canvas reports itself at 900 x 600 on screen, so a click at (x, y) is photo pixel (x, y). */
function canvas() {
  const el = screen.getByRole("group", { name: "Worksheet photo" });
  el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 900, height: 600, right: 900, bottom: 600, x: 0, y: 0,
                                      toJSON: () => ({}) });
  return el;
}
const clickPhoto = (x: number, y: number) => fireEvent.click(canvas(), { clientX: x, clientY: y });
const line = (ref: string) => canvas().querySelector(`line[data-line="${ref}"]`)!;
const button = (name: RegExp | string) => screen.getByRole("button", { name });

beforeEach(() => {
  vi.spyOn(download, "downloadBlob").mockImplementation(() => {});
});

describe("Worksheet mode", () => {
  it("uploads a page, picks lines on the photo, and previews the writing", async () => {
    const user = userEvent.setup();
    const { fills } = fakeApi();
    openWorksheet();
    expect(await screen.findByText("Fill in a worksheet")).toBeInTheDocument();
    await uploaded(user);

    await user.click(line("d2"));
    await user.click(line("d0"));
    const section = screen.getByRole("button", { name: /Section 1/ }).closest("li")!;
    expect(within(section).getByText("Line 3")).toBeInTheDocument();
    expect(within(section).getByText("Line 1")).toBeInTheDocument();
    expect(button("Preview")).toBeDisabled();

    await user.type(within(section).getByRole("textbox", { name: "Text" }), "Ion Popescu{enter}{enter}12 ani");
    await user.click(button("Preview"));
    await waitFor(() => expect(fills).toHaveLength(1));
    expect(fills[0]).toMatchObject({
      library_id: "demo", output: "photo", format: "jpeg", upscale: 1, page_quad: null, frames: [],
      sections: [{ lines: [2, 0], line_list: [], text: ["Ion Popescu", "12 ani"], indent: true, spacing_scale: 1 }],
    });
    expect(await screen.findByRole("img", { name: /with the handwriting written on it/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Written" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Section 1: 2 lines, written smaller (85%) to fit")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Your page" }));
    await user.click(line("d1"));
    expect(screen.getByRole("tab", { name: /Written.*out of date/ })).toBeInTheDocument();
  });

  it("downloads an A4 PDF once the page corners are set", async () => {
    const user = userEvent.setup();
    const { fills } = fakeApi();
    openWorksheet();
    await uploaded(user);
    await user.click(line("d1"));
    await user.type(screen.getByRole("textbox", { name: "Text" }), "Răspuns");
    await user.click(screen.getByRole("radio", { name: "A4 page" }));
    await user.click(screen.getByRole("radio", { name: "PDF" }));
    expect(screen.getByText(/needs the page's four corners/)).toBeInTheDocument();
    expect(button(/Download/)).toBeDisabled();

    await user.click(button("Use the whole photo"));
    await user.click(button(/Download/));
    await waitFor(() => expect(download.downloadBlob).toHaveBeenCalledOnce());
    expect(vi.mocked(download.downloadBlob).mock.calls[0]?.[1]).toBe("worksheet-a4.pdf");
    expect(fills.at(-1)).toMatchObject({ output: "a4", format: "pdf", upscale: 2,
                                         page_quad: [[0, 0], [900, 0], [900, 600], [0, 600]] });
  });

  it("draws a missing line, clicks page corners in any order, and drags one", async () => {
    const user = userEvent.setup();
    const { fills } = fakeApi();
    openWorksheet();
    await uploaded(user);

    await user.click(button("Draw a missing line"));
    expect(screen.getByText("Click where the missing line starts.")).toBeInTheDocument();
    clickPhoto(500, 82);
    expect(screen.getByText("Now click where the line ends.")).toBeInTheDocument();
    clickPhoto(120, 80);
    expect(screen.getByText("Drawn line 1")).toBeInTheDocument();

    await user.click(button("Click the corners"));
    for (const [x, y] of [[880, 590], [10, 8], [5, 595], [890, 12]] as const) clickPhoto(x, y);
    expect(screen.getByText(/Click a line to give it to/)).toBeInTheDocument();       // back to picking lines
    const topLeft = screen.getByRole("button", { name: /Page corner, top left/ });
    topLeft.focus();
    await user.keyboard("{ArrowRight}{Shift>}{ArrowDown}{/Shift}");                   // 1 px right, 10 px down

    await user.type(screen.getByRole("textbox", { name: "Text" }), "Data: 1 decembrie");
    await user.click(button("Preview"));
    await waitFor(() => expect(fills).toHaveLength(1));
    expect(fills[0]!.sections[0]!.line_list).toEqual([{ x0: 120, x1: 500, k: [2 / 380, 80 - (2 / 380) * 120] }]);
    expect(fills[0]!.page_quad).toEqual([[11, 18], [890, 12], [880, 590], [5, 595]]);
  });

  it("adds lines from the list too, for keyboard users", async () => {
    const user = userEvent.setup();
    fakeApi();
    openWorksheet();
    await uploaded(user);
    await user.selectOptions(screen.getByLabelText("Add a detected line"), "d1");
    expect(screen.getByText("Line 2")).toBeInTheDocument();
    await user.click(button("Take Line 2 out of section 1"));
    expect(screen.queryByText("Line 2")).not.toBeInTheDocument();
  });

  it("glues a picture into a frame", async () => {
    const user = userEvent.setup();
    const { fills } = fakeApi();
    openWorksheet();
    await uploaded(user);
    await user.click(line("d0"));
    await user.type(screen.getByRole("textbox", { name: "Text" }), "Arborele");

    await user.upload(screen.getByLabelText("Add a picture…"), photo());
    expect(await screen.findByText(/Click the four corners of the frame for Picture 1 \(0 of 4\)/)).toBeInTheDocument();
    for (const [x, y] of [[700, 560], [100, 400], [700, 400], [100, 560]] as const) clickPhoto(x, y);
    expect(screen.getByText("4/4 corners")).toBeInTheDocument();

    await user.click(button("Preview"));
    await waitFor(() => expect(fills).toHaveLength(1));
    expect(fills[0]!.frames).toEqual([{ picture_id: "a".repeat(31) + "1", quad: [[100, 400], [700, 400], [700, 560], [100, 560]], inset: 14 }]);
  });

  it("explains a fill the API refuses", async () => {
    const user = userEvent.setup();
    fakeApi({ fillReply: () => ({ status: 422, detail: "The text does not fit on the chosen lines, even written small." }) });
    openWorksheet();
    await uploaded(user);
    await user.click(line("d0"));
    await user.type(screen.getByRole("textbox", { name: "Text" }), "prea mult text");
    await user.click(button("Preview"));
    expect(await screen.findByRole("alert")).toHaveTextContent("does not fit on the chosen lines");
  });

  it("reopens the page you were working on after a reload", async () => {
    const layout = { ...newLayout(), sections: [{ id: "s1", lines: ["d1"], text: "Salut", indent: false, size: 0.9 }] };
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ worksheetId: WORKSHEET.worksheet_id, layout, output: DEFAULT_OUTPUT }));
    fakeApi();
    openWorksheet();
    expect(await screen.findByText("Line 2")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Text" })).toHaveValue("Salut");
  });

  it("starts fresh when the saved page has expired on the server", async () => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ worksheetId: "f".repeat(32), layout: newLayout(), output: DEFAULT_OUTPUT }));
    fakeApi({ worksheet: null });
    openWorksheet();
    expect(await screen.findByText("Fill in a worksheet")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("deletes the photo from the server, after asking", async () => {
    const user = userEvent.setup();
    const { worksheetCalls } = fakeApi();
    openWorksheet();
    await uploaded(user);
    await user.click(button("Delete from server…"));
    await user.click(button("Keep"));
    expect(worksheetCalls.some((c) => c.method === "DELETE")).toBe(false);
    await user.click(button("Delete from server…"));
    await user.click(button("Delete"));
    expect(await screen.findByText("Fill in a worksheet")).toBeInTheDocument();
    expect(worksheetCalls.at(-1)).toMatchObject({ method: "DELETE" });
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });
});

describe("describeFit", () => {
  it("turns the API's fill log into sentences", () => {
    expect(describeFit("page: 4 lines, size 0.95, 3 left empty | page: 1 lines, size 0.72, 0 left empty")).toEqual([
      "Section 1: 4 lines, 3 lines left empty",
      "Section 2: 1 line, written smaller (72%) to fit",
    ]);
  });
});
