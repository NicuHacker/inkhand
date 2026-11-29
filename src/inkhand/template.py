"""Printable sample sheet: one box per character (x3 variants), corner markers for alignment,
and a page of common words + a free paragraph. Writes a PDF and a layout JSON describing every box.

The layout JSON is the starting point for automatic extraction from the template (see ROADMAP).
"""
from __future__ import annotations

import json

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

CHARS = (list("abcdefghijklmnopqrstuvwxyzăâîșț") + list("ABCDEFGHIJKLMNOPQRSTUVWXYZĂÂÎȘȚ")
         + list("0123456789") + list(".,;:!?-()\"'/+=%"))
WORDS = ["și", "în", "de", "ce", "la", "cu", "are", "mama", "tata", "bunica", "bunicul", "familia",
         "arborele", "genealogic", "generații", "căsătorit", "copii", "frați", "surori", "importanța",
         "cunoașterii", "ereditate", "Ion", "Vasile", "Andreea", "Amelia"]
PARAGRAPH = ("„Arborele genealogic ne arată legăturile dintre rude și ne ajută să înțelegem cum se transmit "
             "caracterele ereditare de la o generație la alta. Fiecare familie are povestea ei.”")


def make_template(pdf_path: str, layout_path: str, chars=CHARS, words=WORDS, variants: int = 3):
    try:
        pdfmetrics.registerFont(TTFont("F", FONT))
        pdfmetrics.registerFont(TTFont("FB", FONT_BOLD))
        regular, bold = "F", "FB"
    except Exception:                                    # fonts missing: fall back (no diacritics in labels)
        regular, bold = "Helvetica", "Helvetica-Bold"
    PW, PH = A4
    GUIDE, LABEL = (0.96, 0.62, 0.30), (0.45, 0.45, 0.45)   # orange guides drop out of the ink mask
    M, MARK, COLS = 14 * mm, 7 * mm, 10
    CW, CH, LH, GX, GY = 17 * mm, 19 * mm, 4.5 * mm, 1.2 * mm, 1.8 * mm
    X0 = (PW - (COLS * CW + (COLS - 1) * GX)) / 2
    Y_TOP = PH - M - MARK - 12 * mm
    to_mm = lambda x, yt, w, h: [round(x / mm, 2), round((PH - yt) / mm, 2), round(w / mm, 2), round(h / mm, 2)]
    layout = {"page_size_mm": [210, 297], "marks_mm": [], "pages": []}
    c = canvas.Canvas(pdf_path, pagesize=A4)

    def marks():
        pts = [(M, PH - M - MARK), (PW - M - MARK, PH - M - MARK), (M, M), (PW - M - MARK, M)]
        c.setFillColorRGB(0, 0, 0)
        for x, y in pts:
            c.rect(x, y, MARK, MARK, stroke=0, fill=1)
        layout["marks_mm"] = [[round(x / mm, 2), round((PH - y - MARK) / mm, 2), round(MARK / mm, 2)] for x, y in pts]

    def header(page, total, title):
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.setFont(bold, 11)
        c.drawString(M + MARK + 4 * mm, PH - M - 5 * mm, title)
        c.setFont(regular, 8)
        c.setFillColorRGB(*LABEL)
        c.drawRightString(PW - M - MARK - 4 * mm, PH - M - 5 * mm, f"{page}/{total}")

    def box(x, y_top, w, h, label, base_frac):
        c.setFont(regular, 8)
        c.setFillColorRGB(*LABEL)
        c.drawCentredString(x + w / 2, y_top - LH + 1.3 * mm, label) if len(label) == 1 else \
            c.drawString(x + 1 * mm, y_top - LH + 1.3 * mm, label)
        c.setStrokeColorRGB(*GUIDE)
        c.setLineWidth(0.6)
        c.rect(x, y_top - LH - h, w, h, stroke=1, fill=0)
        c.setDash(1.2, 1.6)
        b = y_top - LH - h * base_frac
        c.line(x + 1 * mm, b, x + w - 1 * mm, b)
        c.setDash()
        return to_mm(x, y_top - LH, w, h)

    cells = [ch for ch in chars for _ in range(variants)]
    rows = int((Y_TOP - (M + MARK + 6 * mm)) // (CH + LH + GY))
    per = rows * COLS
    chunks = [cells[i:i + per] for i in range(0, len(cells), per)]
    total = len(chunks) + 1
    for pi, chunk in enumerate(chunks, 1):
        marks()
        header(pi, total, f"Write each character {variants} times, naturally, with the same pen")
        entries = []
        for i, ch in enumerate(chunk):
            r, col = divmod(i, COLS)
            bx = box(X0 + col * (CW + GX), Y_TOP - r * (CH + LH + GY), CW, CH, ch, 0.68)
            entries.append({"char": ch, "variant": i % variants, "box_mm": bx, "baseline_frac": 0.68})
        layout["pages"].append({"page": pi, "kind": "chars", "cells": entries})
        c.showPage()

    marks()
    header(total, total, "Words and a paragraph, written the way you normally write")
    WC, WW, WH = 3, 56 * mm, 15 * mm
    WX0 = (PW - (WC * WW + (WC - 1) * 3 * mm)) / 2
    entries, y = [], Y_TOP
    for i, w in enumerate(words):
        r, col = divmod(i, WC)
        yl = Y_TOP - r * (WH + LH + GY)
        bx = box(WX0 + col * (WW + 3 * mm), yl, WW, WH, w, 0.66)
        entries.append({"word": w, "box_mm": bx, "baseline_frac": 0.66})
        y = yl - LH - WH
    c.setFont(regular, 8)
    c.setFillColorRGB(*LABEL)
    c.drawString(WX0, y - 6 * mm, "Copy this paragraph on the lines below:")
    c.drawString(WX0, y - 10 * mm, PARAGRAPH[:95])
    c.drawString(WX0, y - 13.5 * mm, PARAGRAPH[95:])
    para, ly = [], y - 21 * mm
    c.setStrokeColorRGB(*GUIDE)
    while ly > M + MARK + 6 * mm:
        c.line(WX0, ly, PW - WX0, ly)
        para.append(round((PH - ly) / mm, 2))
        ly -= 9 * mm
    layout["pages"].append({"page": total, "kind": "words", "cells": entries, "paragraph_lines_mm": para})
    c.showPage()
    c.save()
    json.dump(layout, open(layout_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return total
