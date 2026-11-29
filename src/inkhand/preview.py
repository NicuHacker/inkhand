"""Visual checks: every glyph variant on its baseline, one cell per character."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .hand import Hand


def contact_sheet(lib_dir: Path, out: str, cols: int = 8, cell=(150, 170), scale: float = 0.55) -> str:
    hand = Hand(lib_dir)
    keys = list(hand.glyphs)
    rows = (len(keys) + cols - 1) // cols
    cw, ch = cell
    sheet = np.full((rows * ch, cols * cw, 3), 255, np.uint8)
    for i, key in enumerate(keys):
        r, c = divmod(i, cols)
        ox, oy = c * cw, r * ch
        base_y = oy + 110
        cv2.line(sheet, (ox + 4, base_y), (ox + cw - 4, base_y), (90, 90, 230), 1)
        cv2.putText(sheet, f"U+{ord(key):04X}", (ox + 4, oy + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 140, 0), 1)
        x = ox + 4
        for g in hand.glyphs[key]:
            a = cv2.resize(g.alpha, None, fx=scale, fy=scale)
            top = int(base_y - g.baseline * scale)
            h, w = a.shape
            y0, y1 = max(top, oy), min(top + h, oy + ch)
            if y1 <= y0 or x + w > ox + cw:
                continue
            al = a[y0 - top:y1 - top, :, None]
            sub = sheet[y0:y1, x:x + w].astype(np.float32)
            sheet[y0:y1, x:x + w] = (sub * (1 - al) + np.array([140, 40, 30]) * al).astype(np.uint8)
            x += w + 2
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(out, sheet):
        raise OSError(f"could not write {out}")
    return out
