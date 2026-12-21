"""Shared sizes and colours: font, background and profile must agree."""
UPM, ADVANCE, ASCENT, DESCENT = 1000, 500, 900, -350
FONT_SIZE = 20                                       # pt, the default
SIZES = (16, 20, 24, 28)                             # multiples of 4: cells are whole points


def line_h(size: int) -> int:
    return size * (ASCENT - DESCENT) // UPM


# iTerm2 tiles from the bottom edge of the window; at a height of 2 + line_h*n + 2
# the line lands on the text baseline (measured from a screenshot at 20 pt)
DROP = 1  # pt (2 px on Retina): the text stands a touch above the line, not on it


def line_y(size: int) -> int:
    """pt from the top of the tile."""
    return round(size * ASCENT / UPM) - 2 + DROP


LINE_H = line_h(FONT_SIZE)                           # 25 pt
SCALE = 2                                            # Retina

FONT_FAMILY, FONT_PS, FONT_FILE = "Notebook Mono", "NotebookMono-Regular", "NotebookMono-Regular.ttf"

PAPER = (0xFD, 0xFC, 0xF6)
GRID = (0xBF, 0xD7, 0xEF)
MARGIN = (0xE8, 0x88, 0x88)
INK = (0x1F, 0x3A, 0x93)
# ANSI 0..15: all must be readable on paper (covered by a test)
ANSI = [
    (0x22, 0x22, 0x22), (0xB0, 0x2A, 0x1E), (0x1E, 0x6B, 0x32), (0x8A, 0x5A, 0x00),
    (0x1F, 0x3A, 0x93), (0x7B, 0x2D, 0x8E), (0x0B, 0x66, 0x72), (0xE3, 0xEA, 0xF6),
    (0x5F, 0x63, 0x70), (0xC0, 0x39, 0x2B), (0x25, 0x75, 0x3B), (0x94, 0x60, 0x00),
    (0x2A, 0x4F, 0xC0), (0x93, 0x39, 0xA8), (0x0E, 0x72, 0x80), (0x22, 0x22, 0x22),
]
HIGHLIGHT = 7  # the light-ansi theme paints your messages with this colour as a background
STYLES = ("grid", "ruled")
