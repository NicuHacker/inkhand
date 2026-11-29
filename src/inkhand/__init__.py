"""inkhand: turn photos of your handwriting into a font-free handwriting renderer."""
from .hand import Hand
from .render import PageStyle, render_text

__all__ = ["Hand", "PageStyle", "render_text"]
__version__ = "0.1.0"
