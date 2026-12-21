"""Builds the monospaced Notebook Mono font from Bad Script (OFL)."""
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import flagOverlapSimple

from . import config as c, marks

SOURCE = Path(__file__).resolve().parent.parent / "vendor" / "BadScript-Regular.ttf"
PAD = 10          # keeps antialiasing inside the cell
BODY_TOP = 650    # above this only ascenders and accents are squeezed
FIGURES = "0123456789%"
FIGURE_HEIGHT = 700
# Bad Script is a hairline on screen: draw every glyph several times, slightly shifted
BOLD_X, BOLD_Y = (-14, 0, 14), (-5, 10)


def lining(glyph):
    """Bad Script has old-style figures hanging below the line: stand them on it."""
    low, high = glyph.yMin, glyph.yMax
    coords = glyph.coordinates
    for i, (x, y) in enumerate(coords):
        coords[i] = (x, round((y - low) * (FIGURE_HEIGHT + 10) / (high - low)) - 10)


def embolden(glyph, glyf):
    """Thicker strokes: the union of shifted copies (same direction, so holes stay)."""
    if glyph.numberOfContours <= 0:
        return glyph
    pen = TTGlyphPen(None)
    for dx in BOLD_X:
        for dy in BOLD_Y:
            glyph.draw(TransformPen(pen, (1, 0, 0, 1, dx, dy)), glyf)
    bold = pen.glyph()
    bold.flags[0] |= flagOverlapSimple
    return bold


def fit(glyph):
    """iTerm2 cuts whatever leaves the cell: squeeze long tails and tall accents."""
    if glyph.numberOfContours <= 0:
        return
    low, high = c.DESCENT + PAD, c.ASCENT - PAD
    down = min(1.0, low / glyph.yMin) if glyph.yMin < 0 else 1.0
    up = min(1.0, (high - BODY_TOP) / (glyph.yMax - BODY_TOP)) if glyph.yMax > BODY_TOP else 1.0
    coords = glyph.coordinates
    for i, (x, y) in enumerate(coords):
        if y < 0:
            coords[i] = (x, round(y * down))
        elif y > BODY_TOP:
            coords[i] = (x, round(BODY_TOP + (y - BODY_TOP) * up))


def build(out: Path, source: Path = SOURCE) -> Path:
    font = TTFont(source)
    glyphs, hmtx, glyf = font.getGlyphSet(), font["hmtx"], font["glyf"]
    letters = {name for code, name in font.getBestCmap().items() if chr(code).isalpha()}
    figures = {font.getBestCmap()[ord(ch)] for ch in FIGURES}
    new = {}
    for name in font.getGlyphOrder():
        width = hmtx[name][0]
        # Letters fill the cell exactly so that joining strokes meet;
        # other glyphs are only narrowed and centred.
        sx = c.ADVANCE / width if width else 1.0
        if name not in letters:
            sx = min(sx, 1.0)
        dx = (c.ADVANCE - width * sx) / 2 if width else 0
        pen = TTGlyphPen(None)
        outline = DecomposingRecordingPen(glyphs)  # decompose composite glyphs
        glyphs[name].draw(outline)
        outline.replay(TransformPen(pen, (sx, 0, 0, 1, dx, 0)))
        new[name] = pen.glyph()
    for name, glyph in new.items():
        glyf[name] = glyph
    for name, glyph in new.items():
        glyph.recalcBounds(glyf)
        if name in figures:
            lining(glyph)
            glyph.recalcBounds(glyf)
        glyph = glyf[name] = embolden(glyph, glyf)
        glyph.recalcBounds(glyf)
        fit(glyph)
        glyph.recalcBounds(glyf)
        hmtx[name] = (c.ADVANCE, getattr(glyph, "xMin", 0))

    marks.add(font, c.ADVANCE)

    # Kerning, ligatures and hinting break the monospace grid
    for tag in ("GPOS", "GSUB", "GDEF", "kern", "fpgm", "prep", "cvt ", "hdmx", "LTSH", "VDMX", "DSIG"):
        if tag in font:
            del font[tag]

    hhea, os2 = font["hhea"], font["OS/2"]
    hhea.ascent, hhea.descent, hhea.lineGap = c.ASCENT, c.DESCENT, 0
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = c.ASCENT, c.DESCENT, 0
    os2.usWinAscent, os2.usWinDescent = c.ASCENT, -c.DESCENT
    os2.xAvgCharWidth = c.ADVANCE
    os2.panose.bProportion = 9
    font["post"].isFixedPitch = 1

    names = {1: c.FONT_FAMILY, 2: "Regular", 3: c.FONT_PS, 4: c.FONT_FAMILY, 6: c.FONT_PS}
    table = font["name"]
    table.names = [r for r in table.names if r.nameID not in (*names, 16, 17)]
    for name_id, value in names.items():
        table.setName(value, name_id, 3, 1, 0x409)
    font.save(out)
    return out
