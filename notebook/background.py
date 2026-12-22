"""Background tile (PNG, no external libraries): grid or ruled."""
from __future__ import annotations  # the system python3 on macOS may be 3.9

import struct
import zlib
from pathlib import Path

from . import config as c

# A wide tile, so the red margin line does not repeat inside the window
# iTerm2 shrinks a wider picture, and then the squares no longer match the rows
# iTerm2 maps one picture pixel to one screen pixel, so the picture is drawn for the display's scale
def max_width_px(scale: int) -> int:
    # measured on a 2560 px wide 1x display: iTerm2 shrinks anything wider than about 3900 px
    return 10240 if scale >= 2 else 3800


def width_pt(size: int = c.FONT_SIZE, scale: int = c.SCALE) -> int:
    line_h = c.line_h(size)
    return line_h * min(160, max_width_px(scale) // scale // line_h)


def pixel(style: str, x: int, y: int, size: int = c.FONT_SIZE, line_y: int | None = None, scale: int = c.SCALE) -> tuple:
    step = c.line_h(size) * scale
    if 2 * scale <= x < 3 * scale:
        return c.MARGIN
    if 0 <= y - (c.line_y(size) if line_y is None else line_y) * scale < scale or (style == "grid" and x % step < scale):
        return c.GRID
    return c.PAPER


def png(style: str, size: int = c.FONT_SIZE, line_y: int | None = None, scale: int = c.SCALE) -> bytes:
    if style not in c.STYLES:
        raise ValueError(f"unknown style: {style}")
    w, h = width_pt(size, scale) * scale, c.line_h(size) * scale
    line = lambda y: b"\0" + bytes(v for x in range(w) for v in pixel(style, x, y, size, line_y, scale))
    raw = b"".join(line(y) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ppm = round(72 * scale / 0.0254)  # 144 dpi at 2x: the size in points is half the size in pixels
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def fits(path: Path, size: int, scale: int = c.SCALE) -> bool:
    """False for a missing picture or one made with another width."""
    if not path.exists():
        return False
    with path.open("rb") as file:
        return file.read(20)[16:] == struct.pack(">I", width_pt(size, scale) * scale)


def build(out: Path, style: str, size: int = c.FONT_SIZE, scale: int = c.SCALE) -> Path:
    out.write_bytes(png(style, size, None, scale))
    return out
