"""Request and response models. Limits here are the API's contract; the engine itself is not exposed."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

HEX_COLOR = r"^#[0-9a-fA-F]{6}$"
Point = tuple[float, float]
Quad = Annotated[list[Point], Field(min_length=4, max_length=4, description="corners TL, TR, BR, BL in photo pixels")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# -- rendering ---------------------------------------------------------------------------------
class StyleIn(Strict):
    paper: Literal["ruled", "blank"] = "ruled"
    page: Literal["a4", "a5", "letter"] = "a4"
    line_mm: float = Field(8.0, ge=5, le=16, description="ruled line spacing")
    size: float = Field(1.12, ge=0.6, le=1.8, description="letter size relative to the line spacing")
    ink: str = Field("#222a78", pattern=HEX_COLOR)
    bold: int = Field(1, ge=0, le=3)
    indent: bool = True
    dpi: int = Field(150, ge=50, le=300, description="use ~80 for live previews, 300 for export")
    seed: int = Field(1, ge=0, le=2**31 - 1, description="same seed and settings give the same page")


class RenderIn(Strict):
    library_id: str
    text: str = ""
    style: StyleIn = Field(default_factory=StyleIn)
    format: Literal["png", "jpeg", "pdf"] = "png"
    page: int = Field(0, ge=0, description="page to return for png/jpeg; pdf always has every page")


# -- samples and libraries ---------------------------------------------------------------------
class SampleOut(BaseModel):
    sample_id: str
    width: int
    height: int
    expires_at: float | None


class LayoutOut(BaseModel):
    id: str
    description: str
    image_size: list[int] | None = None


class SheetIn(Strict):
    sample_id: str
    layout_id: str = Field(description="a layout file's id, or `guide-<page>` for a page of the writing guide")


class LibraryCreate(Strict):
    """Build a library from one sheet (`sample_id` + `layout_id`) or from several (`sheets`)."""
    sample_id: str | None = None
    layout_id: str | None = None
    sheets: list[SheetIn] | None = Field(None, min_length=1, max_length=6)

    @model_validator(mode="after")
    def one_way(self):
        single = self.sample_id is not None or self.layout_id is not None
        if self.sheets is not None and single:
            raise ValueError("give either `sheets`, or `sample_id` and `layout_id`, not both")
        if self.sheets is None and not (self.sample_id and self.layout_id):
            raise ValueError("give `sample_id` and `layout_id`, or `sheets`")
        return self

    def sheet_list(self) -> list[SheetIn]:
        return self.sheets or [SheetIn(sample_id=self.sample_id, layout_id=self.layout_id)]


class GuidePage(BaseModel):
    page: int
    layout_id: str
    lines: list[str] = Field(description="one string per ruled line; each character is written `variants` times")


class GuideOut(BaseModel):
    variants: int
    pages: list[GuidePage]


class GroupReport(BaseModel):
    char: str
    box: list[int] = Field(description="x0, y0, x1, y1 in the pixels of the uploaded photo")
    variants: int


class LineReport(BaseModel):
    chars: str
    status: Literal["ok", "unsure", "unclear", "missing"] = Field(
        description="ok: read; unsure: read, but the groups were close together; unclear: could not be "
                    "split into its groups; missing: no line with writing for it")
    box: list[int] | None
    groups: list[GroupReport]


class SheetReport(BaseModel):
    """How one sheet was read. Guided pages report every line; layout sheets only name the sheet."""
    sample_id: str
    layout_id: str
    lines: list[LineReport] = []
    warnings: list[str] = []


class LibraryCreated(BaseModel):
    library_id: str
    job_id: str


class JobOut(BaseModel):
    id: str
    kind: str
    state: Literal["queued", "running", "done", "failed"]
    step: str
    progress: float
    message: str
    result: dict | None


class LibraryOut(BaseModel):
    id: str
    status: Literal["building", "ready", "failed"]
    error: str | None = None
    is_demo: bool = False
    char_count: int = 0
    glyph_count: int = 0
    enabled_count: int = 0
    missing: list[str] = []
    source_line_spacing: float | None = None
    expires_at: float | None = None
    sheets: list[SheetReport] = []


class VariantOut(BaseModel):
    id: str
    url: str
    baseline: float
    sp: float
    width: int
    height: int
    enabled: bool


class CharOut(BaseModel):
    char: str
    codepoint: str
    variants: list[VariantOut]


class VariantPatch(Strict):
    enabled: bool


# -- worksheets --------------------------------------------------------------------------------
class LineOut(BaseModel):
    index: int
    x0: float
    x1: float
    y0: float
    y1: float
    k: tuple[float, float]


class WorksheetOut(BaseModel):
    worksheet_id: str
    width: int
    height: int
    lines: list[LineOut]
    sheet: Quad | None = Field(None, description="corners of a sheet of paper found in the photo, if any")
    expires_at: float | None


class PictureOut(BaseModel):
    picture_id: str
    width: int
    height: int


class LineIn(Strict):
    x0: float
    x1: float
    k: tuple[float, float]


class SectionIn(Strict):
    """Text for a group of lines: detected line indices, explicit (e.g. hand-drawn) lines, or both.

    The lines are written top to bottom, whatever order they are given in.
    """
    lines: list[int] | None = Field(None, description="indices from the worksheet's detected lines")
    line_list: list[LineIn] | None = Field(None, description="explicit lines, in photo pixels")
    text: list[str] = Field(min_length=1, description="paragraphs")
    indent: bool = True
    hang: bool = False
    spacing_scale: float = Field(1.0, ge=0.5, le=2.0)

    @model_validator(mode="after")
    def has_lines(self):
        if not (self.lines or self.line_list):
            raise ValueError("give at least one line, in `lines` or `line_list`")
        return self


class FrameIn(Strict):
    picture_id: str
    quad: Quad
    inset: float = Field(14, ge=0, le=200)


class FillIn(Strict):
    library_id: str
    sections: list[SectionIn] = Field(min_length=1)
    frames: list[FrameIn] = []
    page_quad: Quad | None = None
    ink: str = Field("#161e68", pattern=HEX_COLOR)
    seed: int = Field(7, ge=0, le=2**31 - 1)
    upscale: int = Field(2, ge=1, le=3)
    output: Literal["photo", "scan", "a4"] = "photo"
    format: Literal["jpeg", "png", "pdf"] = "jpeg"

    @model_validator(mode="after")
    def scan_needs_corners(self):
        if self.output != "photo" and self.page_quad is None:
            raise ValueError("`scan` and `a4` output need `page_quad` (the page's four corners)")
        return self


class WriteIn(Strict):
    """Text to write across a photographed blank sheet, in the style of the Write page."""
    library_id: str
    text: str = Field(min_length=1)
    style: StyleIn = Field(default_factory=StyleIn)
    page_quad: Quad | None = Field(None, description="the sheet's corners; default: the ones found on upload, "
                                                     "else the whole photo")
    format: Literal["jpeg", "png", "pdf"] = "jpeg"
