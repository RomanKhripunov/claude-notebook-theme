"""Shift the paper so that lines sit under the text in this window (standard library only).

iTerm2 tiles the background from the bottom edge. A window with a title bar is snapped to a
whole number of rows; a hotkey, full screen or title-less one may not be, so it is measured.
"""
from __future__ import annotations  # the system python3 on macOS may be 3.9

import fcntl
import json
import os
import plistlib
import struct
import subprocess
import sys
import termios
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
    return (MARGIN + c.baseline(size) + c.DROP - height) % c.line_h(size)


def is_free_height(profile_name: str) -> bool:
    out = subprocess.run(["defaults", "export", "com.googlecode.iterm2", "-"],
                         capture_output=True, check=True).stdout
    return any(p.get("Name") == profile_name and p.get("Window Type", 0) != 0
               for p in plistlib.loads(out).get("New Bookmarks", []))


def fills_window(height: int, rows: int, size: int) -> bool:
    """True if nothing but the text is in the window: less than one row is left over."""
    return 0 <= height - 2 * MARGIN - rows * c.line_h(size) < c.line_h(size)


def terminal(tty: str) -> tuple:
    """(rows, height in pixels); without a name, the terminal of the parent process (Claude Code)."""
    tty = tty or subprocess.run(["ps", "-o", "tty=", "-p", str(os.getppid())],
                                capture_output=True, text=True, check=True).stdout.strip()
    fd = os.open(f"/dev/{tty}", os.O_RDONLY | os.O_NOCTTY)
    try:
        rows, _, _, pixels = struct.unpack("HHHH", fcntl.ioctl(fd, termios.TIOCGWINSZ, bytes(8)))
    finally:
        os.close(fd)
    return rows, pixels


def font_size(rows: int, pixels: int, scale: float) -> int | None:
    """The size shown now (Cmd +/- included): a cell is size * 1.25 points high, rounded up."""
    if not rows or not pixels:
        return None
    return int(pixels / rows / scale) * c.UPM // (c.ASCENT - c.DESCENT)


SCALE_JS = """ObjC.import("AppKit"); ObjC.import("CoreGraphics");
function scaleAt(x, y) {  // y counted from the top of the main screen, as windows report it
  const top = $.NSScreen.screens.objectAtIndex(0).frame.size.height;
  for (let i = 0; i < $.NSScreen.screens.count; i++) {
    const s = $.NSScreen.screens.objectAtIndex(i), f = s.frame;
    if (x >= f.origin.x && x < f.origin.x + f.size.width &&
        top - y >= f.origin.y && top - y < f.origin.y + f.size.height) return s.backingScaleFactor;
  }
  return $.NSScreen.mainScreen.backingScaleFactor;
}
function list(option) {
  return ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(option, 0)))
    .filter(w => w.kCGWindowOwnerName == "iTerm2" && w.kCGWindowBounds.Height > 100);
}
const w = list(1)[0] || list(0)[0];
w ? scaleAt(w.kCGWindowBounds.X + w.kCGWindowBounds.Width / 2, w.kCGWindowBounds.Y + w.kCGWindowBounds.Height / 2)
  : $.NSScreen.mainScreen.backingScaleFactor
"""


def screen_scale() -> float:
    """Scale of the display that shows the terminal (it may not be the one with the menu bar)."""
    return float(subprocess.run(["osascript", "-l", "JavaScript", "-e", SCALE_JS],
                                capture_output=True, text=True, check=True).stdout)


def ensure(home: Path, style: str, size: int) -> bool:
    """Adds the profile and the paper for a size that was not installed. True if added."""
    path = home / "Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    if any(p["Guid"] == profile.guid(style, size) for p in doc["Profiles"]):
        return False
    image = home / "Library/Application Support/claude-notebook" / f"{style}-{size}.png"
    background.build(image, style, size)
    doc["Profiles"].append(profile.profile(style, image, size))
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def window_height() -> int | None:
    out = subprocess.run(["osascript", "-l", "JavaScript", "-e", HEIGHT_JS],
                         capture_output=True, text=True, check=True).stdout.strip()
    return round(float(out)) if out else None


def apply(home: Path, style: str, size: int, height: int | None, scale: int = c.SCALE) -> bool:
    """Writes the shifted tile and points the profile at it. True if the profile changed."""
    data = home / "Library/Application Support/claude-notebook"
    path = home / "Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json"
    line = c.line_y(size) if height is None else offset(size, height)
    image = data / (f"{style}-{size}-y{line}.png" if scale == c.SCALE else f"{style}-{size}-x{scale}-y{line}.png")
    if not background.fits(image, size, scale):
        image.write_bytes(background.png(style, size, line, scale))
    doc = json.loads(path.read_text(encoding="utf-8"))
    entry = next(p for p in doc["Profiles"] if p["Guid"] == profile.guid(style, size))
    if entry["Background Image Location"] == str(image):
        return False
    entry["Background Image Location"] = str(image)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def realign(home: Path, style: str, size: int, window_profile: str, tty: str) -> bool:
    height = window_height()
    if height and not is_free_height(window_profile) and not fills_window(height, terminal(tty)[0], size):
        height = None
    return apply(home, style, size, height, max(1, round(screen_scale())))


def follow(home: Path, style: str, window_profile: str, tty: str, previous: str) -> dict | None:
    """Realigns after a resize or Cmd +/-. None if the window is as it was (a cheap check)."""
    rows, pixels = terminal(tty)
    grid = f"{rows}x{pixels}"
    if grid == previous:
        return None
    size = font_size(rows, pixels, screen_scale())
    if not size:
        return None
    ensure(home, style, size)
    return {"grid": grid, "size": size, "changed": realign(home, style, size, window_profile, tty)}


def main(argv: list):
    """size [TTY] | ensure STYLE SIZE | STYLE SIZE WINDOW_PROFILE [TTY]
    follow STYLE WINDOW_PROFILE TTY|- PREVIOUS|-"""
    if argv[0] not in ("ensure", "follow"):
        # An empty TTY means "this terminal", and it may not arrive as an argument at all
        argv = argv + [""] * ((2 if argv[0] == "size" else 4) - len(argv))
    if argv[0] == "size":
        print(font_size(*terminal(argv[1]), screen_scale()) or "")
    elif argv[0] == "follow":
        style, window_profile, tty, previous = argv[1:5]
        state = follow(Path.home(), style, window_profile, "" if tty == "-" else tty, previous)
        if state:
            print(json.dumps(state))
    elif argv[0] == "ensure":
        if ensure(Path.home(), argv[1], int(argv[2])):
            print("changed")
    else:
        style, size, window_profile, tty = argv[0], int(argv[1]), argv[2], argv[3]
        if realign(Path.home(), style, size, window_profile, tty):
            print("changed")


if __name__ == "__main__":
    main(sys.argv[1:])
