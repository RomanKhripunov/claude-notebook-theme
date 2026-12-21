"""Shift the paper so that lines sit under the text in this window (standard library only).

iTerm2 tiles the background from the bottom edge. A regular window is a whole number
of rows high; a hotkey or full screen window is not, so its height has to be measured.
"""
from __future__ import annotations  # the system python3 on macOS may be 3.9

import json
import plistlib
import subprocess
import sys
from pathlib import Path

from . import background, config as c, profile

MARGIN = 2  # pt, iTerm2 top and bottom margin
HEIGHT_JS = """ObjC.import("CoreGraphics");
function list(option) {
  return ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(option, 0)))
    .filter(w => w.kCGWindowOwnerName == "iTerm2" && w.kCGWindowBounds.Height > 100);
}
const w = list(1)[0] || list(0)[0];
w ? w.kCGWindowBounds.Height : ""
"""


def offset(size: int, height: int) -> int:
    """line_y for a terminal area of this height."""
    return (MARGIN + size * c.ASCENT // c.UPM + c.DROP - height) % c.line_h(size)


def is_free_height(profile_name: str) -> bool:
    out = subprocess.run(["defaults", "export", "com.googlecode.iterm2", "-"],
                         capture_output=True, check=True).stdout
    return any(p.get("Name") == profile_name and p.get("Window Type", 0) != 0
               for p in plistlib.loads(out).get("New Bookmarks", []))


def window_height() -> int | None:
    out = subprocess.run(["osascript", "-l", "JavaScript", "-e", HEIGHT_JS],
                         capture_output=True, text=True, check=True).stdout.strip()
    return round(float(out)) if out else None


def apply(home: Path, style: str, size: int, height: int | None) -> bool:
    """Writes the shifted tile and points the profile at it. True if the profile changed."""
    data = home / "Library/Application Support/claude-notebook"
    path = home / "Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json"
    line = c.line_y(size) if height is None else offset(size, height)
    image = data / f"{style}-{size}-y{line}.png"
    if not image.exists():
        image.write_bytes(background.png(style, size, line))
    doc = json.loads(path.read_text(encoding="utf-8"))
    entry = next(p for p in doc["Profiles"] if p["Guid"] == profile.guid(style, size))
    if entry["Background Image Location"] == str(image):
        return False
    entry["Background Image Location"] = str(image)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


if __name__ == "__main__":
    style, size, window_profile = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    height = window_height() if is_free_height(window_profile) else None
    if apply(Path.home(), style, size, height):
        print("changed")
