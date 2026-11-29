"""Shared fixtures. Everything runs on a synthetic handwriting library: no personal sample data needed."""
import json

import cv2
import numpy as np
import pytest

SP = 74.0
CHARS = "abcdefghijklmnopqrstuvwxyzăâîșțABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:!?-()"


@pytest.fixture(scope="session")
def lib_dir(tmp_path_factory):
    """Draw each character 3 times with OpenCV's Hershey font as a stand-in for real glyphs."""
    d = tmp_path_factory.mktemp("lib")
    (d / "glyphs").mkdir()
    fonts = [cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, cv2.FONT_HERSHEY_SIMPLEX, cv2.FONT_HERSHEY_DUPLEX]
    meta = {"source_line_spacing": SP, "glyphs": {}}
    for ch in CHARS:
        label = ch.encode("ascii", "replace").decode()
        for v, font in enumerate(fonts):
            img = np.zeros((110, 90), np.uint8)
            cv2.putText(img, label, (10, 75), font, 1.6, 255, 3, cv2.LINE_AA)
            ys, xs = np.nonzero(img)
            crop = img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            fn = f"glyphs/u{ord(ch):04x}_{v}.png"
            cv2.imwrite(str(d / fn), crop)
            meta["glyphs"].setdefault(ch, []).append({"file": fn, "baseline": float(75 - ys.min()), "sp": SP})
    json.dump(meta, open(d / "lib.json", "w", encoding="utf-8"), ensure_ascii=False)
    return d
