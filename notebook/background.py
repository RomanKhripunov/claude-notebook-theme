"""Background tile (PNG, no external libraries): grid or ruled."""
from __future__ import annotations  # the system python3 on macOS may be 3.9

import struct
import zlib
from pathlib import Path

from . import config as c

# A wide tile, so the red margin line does not repeat inside the window
# iTerm2 shrinks a wider picture, and then the squares no longer match the rows
MAX_WIDTH_PX = 10240


def width_pt(size: int = c.FONT_SIZE) -> int:
    line_h = c.line_h(size)
    return line_h * min(160, MAX_WIDTH_PX // c.SCALE // line_h)


def pixel(style: str, x: int, y: int, size: int = c.FONT_SIZE, line_y: int | None = None) -> tuple:
    step = c.line_h(size) * c.SCALE
    if 2 * c.SCALE <= x < 3 * c.SCALE:
        return c.MARGIN
    if 0 <= y - (c.line_y(size) if line_y is None else line_y) * c.SCALE < c.SCALE or (style == "grid" and x % step < c.SCALE):
        return c.GRID
    return c.PAPER


def png(style: str, size: int = c.FONT_SIZE, line_y: int | None = None) -> bytes:
    if style not in c.STYLES:
        raise ValueError(f"unknown style: {style}")
    w, h = width_pt(size) * c.SCALE, c.line_h(size) * c.SCALE
    line = lambda y: b"\0" + bytes(v for x in range(w) for v in pixel(style, x, y, size, line_y))
    raw = b"".join(line(y) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ppm = round(72 * c.SCALE / 0.0254)  # 144 dpi: the size in points is half the size in pixels
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def fits(path: Path, size: int) -> bool:
    """False for a missing picture or one made with another width."""
    if not path.exists():
        return False
    with path.open("rb") as file:
        return file.read(20)[16:] == struct.pack(">I", width_pt(size) * c.SCALE)


def build(out: Path, style: str, size: int = c.FONT_SIZE) -> Path:
    out.write_bytes(png(style, size))
    return out
