import json
from pathlib import Path

from . import background, config as c, font, profile


def paths(home: Path) -> dict:
    data = home / "Library/Application Support/claude-notebook"
    return {
        "font": home / "Library/Fonts" / c.FONT_FILE,
        **{(style, size): data / f"{style}-{size}.png" for style in c.STYLES for size in c.SIZES},
        "profile": home / "Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json",
    }


def install(home: Path) -> list:
    p = paths(home)
    for path in p.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    font.build(p["font"])
    images = {key: path for key, path in p.items() if isinstance(key, tuple)}
    for (style, size), path in images.items():
        background.build(path, style, size)
    doc = profile.document(images)
    p["profile"].write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return list(p.values())


def uninstall(home: Path) -> list:
    """Removes only its own files."""
    p = paths(home)
    removed = []
    for path in p.values():
        if path.exists():
            path.unlink()
            removed.append(path)
    data = p["grid", c.FONT_SIZE].parent
    for shifted in data.glob("*.png"):  # sizes and shifts added by notebook.align
        shifted.unlink()
    if data.is_dir() and not any(data.iterdir()):
        data.rmdir()
    return removed
