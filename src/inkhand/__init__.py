"""inkhand: turn photos of your handwriting into a font-free handwriting renderer."""
from .hand import Hand
from .render import PageStyle, blank_page, render_pages, render_text, save_pages

__all__ = ["Hand", "PageStyle", "blank_page", "render_pages", "render_text", "save_pages"]
__version__ = "0.1.0"
