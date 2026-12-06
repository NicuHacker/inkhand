"""Read the owner's alphabet sheet as if it were a guided page, and compare with its hand-made layout.

The sheet was not written to the guide, but each ruled line still holds groups of three, so the
guided reader can be checked against `layouts/nicu_alphabet_sheet.json` group by group. The
punctuation on the right of rows 15-18 is painted out first (the layout lists only part of it).

    python scripts/check_guided.py            # needs data/samples/alphabet_sheet.jpg (private)

Prints one row per line and the number of groups that land where the layout puts them, and writes
out/guided_check.jpg with every group outlined. 65 of 72 at the time of writing; the misses are
letters written off the ruled line (yyy, ăăă, nnn) and an F touching the G below it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

from inkhand.guided import draw_report, read_guided_sheet
from inkhand.ink import ink_mask

ROOT = Path(__file__).resolve().parents[1]
PHOTO = ROOT / "data/samples/alphabet_sheet.jpg"
LAYOUT = ROOT / "layouts/nicu_alphabet_sheet.json"
OUT = ROOT / "out"


def main() -> int:
    if not PHOTO.exists():
        print(f"{PHOTO} is not here (it is private and not in git).")
        return 1
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    img = cv2.imread(str(PHOTO))
    m, _ = ink_mask(img)
    hole = np.zeros(m.shape, np.uint8)
    hole[1172:1475, 740:1400] = m[1172:1475, 740:1400] > 0.1          # punctuation of rows 15-18
    img = cv2.inpaint(img, cv2.dilate(hole, np.ones((7, 7), np.uint8)), 5, cv2.INPAINT_TELEA)

    rows = [sorted(layout["rows"][str(r)], key=lambda g: g[1]) for r in range(1, 23)]
    lines = ["".join(g[0] for g in row) for row in rows]
    OUT.mkdir(exist_ok=True)
    meta = read_guided_sheet(img, 0, OUT / "guided_check", lines=lines)
    good = total = 0
    for row, line in zip(rows, meta["report"]["lines"], strict=True):
        expected = {g[0]: (g[1] * layout["scale"], g[2] * layout["scale"]) for g in row}
        cells = []
        for g in line["groups"]:
            x0, _, x1, _ = g["box"]
            e0, e1 = expected[g["char"]]
            iou = max(0, min(x1, e1) - max(x0, e0)) / (max(x1, e1) - min(x0, e0))
            good += iou > 0.5
            cells.append(f"{g['char']}{g['variants']}{'' if iou > 0.5 else '!'}")
        total += len(expected)
        print(f"{line['chars']:8s} {line['status']:8s} {' '.join(cells)}")
    cv2.imwrite(str(OUT / "guided_check.jpg"), draw_report(img, meta["report"]))
    print(f"\n{good} of {total} groups where the layout puts them -> {OUT / 'guided_check.jpg'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
