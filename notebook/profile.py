"""iTerm2 dynamic profiles: added alongside, existing ones are left alone."""
from pathlib import Path

from . import config as c

TITLES = {"grid": "Notebook Grid", "ruled": "Notebook Ruled"}
GUIDS = {"grid": "claude-notebook-grid", "ruled": "claude-notebook-ruled"}


def color(rgb) -> dict:
    r, g, b = (v / 255 for v in rgb)
    return {"Red Component": r, "Green Component": g, "Blue Component": b,
            "Alpha Component": 1, "Color Space": "sRGB"}


def title(style: str, size: int) -> str:
    return TITLES[style] if size == c.FONT_SIZE else f"{TITLES[style]} {size}"


def guid(style: str, size: int) -> str:
    return GUIDS[style] if size == c.FONT_SIZE else f"{GUIDS[style]}-{size}"


def profile(style: str, image: Path, size: int = c.FONT_SIZE) -> dict:
    result = {
        "Name": title(style, size),
        "Guid": guid(style, size),
        "Dynamic Profile Parent Name": "Default",
        "Normal Font": f"{c.FONT_PS} {size}",
        "Use Non-ASCII Font": False,
        "Horizontal Spacing": 1.0,
        "Vertical Spacing": 1.0,
        "Use Bold Font": True,
        "Use Italic Font": True,
        "ASCII Anti Aliased": True,
        "Background Image Location": str(image),
        "Background Image Mode": 1,  # tile
        "Blend": 1.0,
        "Transparency": 0.0,
        "Use Separate Colors for Light and Dark Mode": False,
        "Minimum Contrast": 0.5,
        "Faint Text Alpha": 0.55,  # higher and a suggestion looks typed in, lower is hard to read
        "Background Color": color(c.PAPER),
        "Foreground Color": color(c.INK),
        "Bold Color": color(c.INK),
        "Cursor Color": color(c.INK),
        "Cursor Text Color": color(c.PAPER),
        "Selection Color": color(c.GRID),
        "Selected Text Color": color(c.INK),
    }
    for index, rgb in enumerate(c.ANSI):
        result[f"Ansi {index} Color"] = color(rgb)
    return result


def document(images: dict) -> dict:
    return {"Profiles": [profile(style, image, size) for (style, size), image in images.items()]}
