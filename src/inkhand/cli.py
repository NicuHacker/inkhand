"""inkhand command line.

  inkhand template  sheet.pdf                 printable sample sheet (+ sheet.layout.json)
  inkhand extract   photo.jpg layout.json     cut glyphs from a photographed alphabet sheet
  inkhand build                               clean glyphs and synthesise missing characters
  inkhand write     text.txt out.pdf          render text as handwritten pages
  inkhand lines     worksheet.jpg             show the printed lines detected on a worksheet photo
  inkhand fill      job.json                  write onto photographed worksheet pages
  inkhand contact                             contact sheet of the whole glyph library
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_DATA = Path("data")


def _hand(args):
    from .hand import Hand
    lib = Path(args.lib)
    if not (lib / "lib.json").exists():
        sys.exit(f"No library at {lib}. Run `inkhand extract` and `inkhand build` first.")
    return Hand(lib)


def cmd_template(a):
    from .template import make_template
    layout = a.layout or str(Path(a.out).with_suffix(".layout.json"))
    n = make_template(a.out, layout)
    print(f"{a.out}: {n} pages, layout -> {layout}")


def cmd_extract(a):
    from .extract import extract_sheet
    meta = extract_sheet(a.photo, a.layout, a.out)
    n = sum(len(v) for v in meta["glyphs"].values())
    print(f"{len(meta['glyphs'])} characters, {n} glyph variants -> {a.out}")
    if meta["missing"]:
        print("not found:", " ".join(meta["missing"]))


def cmd_build(a):
    from .library import build_library
    skip = json.load(open(a.layout, encoding="utf-8")).get("skip_variants", []) if a.layout else []
    lib = build_library(a.raw, a.lib, skip=skip)
    n = sum(len(v) for v in lib["glyphs"].values())
    print(f"{len(lib['glyphs'])} characters, {n} glyphs -> {a.lib}")
    if lib["missing"]:
        print("still missing:", " ".join(lib["missing"]))


def cmd_write(a):
    from .render import PageStyle, render_text
    style = PageStyle(line_mm=a.line_mm, paper=a.paper, size=a.size)
    text = sys.stdin.read() if a.text == "-" else open(a.text, encoding="utf-8").read()
    for f in render_text(_hand(a), text, a.out, style, seed=a.seed):
        print(f)


def cmd_lines(a):
    import cv2

    from .rules import printed_lines
    img = cv2.imread(a.image)
    for i, L in enumerate(printed_lines(a.image)):
        p0, p1 = (int(L.x0), int(L.y(L.x0))), (int(L.x1), int(L.y(L.x1)))
        cv2.line(img, p0, p1, (0, 0, 255), 2)
        cv2.putText(img, str(i), (p1[0] + 5, p1[1] + 5), 0, 0.6, (0, 120, 0), 2)
        print(f"{i:3d}  x {L.x0:6.0f}-{L.x1:6.0f}   y {L.y(L.x0):7.1f} -> {L.y(L.x1):7.1f}")
    out = a.out or str(Path(a.image).with_name(Path(a.image).stem + "_lines.jpg"))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(out, img)
    print("->", out)


def cmd_fill(a):
    from .worksheet import run_job
    for f in run_job(a.job, _hand(a), a.out):
        print(f)


def cmd_contact(a):
    from .preview import contact_sheet
    print(contact_sheet(Path(a.lib), a.out))


def main(argv=None):
    p = argparse.ArgumentParser(prog="inkhand", description="Personal handwriting synthesis from phone photos.")
    p.add_argument("--lib", default=str(DEFAULT_DATA / "lib"), help="handwriting library folder (default data/lib)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("template", help="printable sample sheet")
    s.add_argument("out")
    s.add_argument("--layout")
    s.set_defaults(fn=cmd_template)

    s = sub.add_parser("extract", help="cut glyphs out of a photographed alphabet sheet")
    s.add_argument("photo")
    s.add_argument("layout")
    s.add_argument("--out", default=str(DEFAULT_DATA / "raw"))
    s.set_defaults(fn=cmd_extract)

    s = sub.add_parser("build", help="clean glyphs and build the final library")
    s.add_argument("--raw", default=str(DEFAULT_DATA / "raw"))
    s.add_argument("--layout", help="layout file (for its skip_variants list)")
    s.set_defaults(fn=cmd_build)

    s = sub.add_parser("write", help="render text as handwriting")
    s.add_argument("text", help="text file, or - for stdin")
    s.add_argument("out", help=".png/.jpg/.pdf")
    s.add_argument("--paper", default="ruled", help="ruled | blank | path/to/background.jpg")
    s.add_argument("--line-mm", type=float, default=8.0)
    s.add_argument("--size", type=float, default=1.12)
    s.add_argument("--seed", type=int, default=1)
    s.set_defaults(fn=cmd_write)

    s = sub.add_parser("lines", help="detect printed lines on a worksheet photo")
    s.add_argument("image")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_lines)

    s = sub.add_parser("fill", help="write onto photographed worksheet pages from a job file")
    s.add_argument("job")
    s.add_argument("--out", default="out")
    s.set_defaults(fn=cmd_fill)

    s = sub.add_parser("contact", help="contact sheet of the glyph library")
    s.add_argument("--out", default="contact_sheet.png")
    s.set_defaults(fn=cmd_contact)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
