"""Hand-drawn prompt arrow, corner, bullets and triangles for the terminal symbols."""
import math

from fontTools.pens.ttGlyphPen import TTGlyphPen


def stroke(pen, points: list, width: int):
    """A pen line along the points, thinner at both ends."""
    left, right = [], []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
        length = math.hypot(bx - ax, by - ay) or 1
        half = width / 2 * (0.7 if i in (0, len(points) - 1) else 1)
        nx, ny = -(by - ay) / length * half, (bx - ax) / length * half
        left.append((round(x + nx), round(y + ny)))
        right.append((round(x - nx), round(y - ny)))
    outline = left + right[::-1]
    pen.moveTo(outline[0])
    for point in outline[1:]:
        pen.lineTo(point)
    pen.closePath()


def blot(pen, x: int, y: int, radius: int):
    """An uneven ink dot (clockwise, like the strokes)."""
    wobble = (1.0, 0.93, 1.05, 0.97, 1.08, 0.95, 1.02, 0.9, 1.04, 0.98, 1.06, 0.94)
    points = []
    for i, k in enumerate(wobble):
        angle = -2 * math.pi * i / len(wobble)
        points.append((round(x + radius * k * math.cos(angle)), round(y + radius * k * math.sin(angle))))
    pen.moveTo(points[0])
    for i in range(1, len(points), 2):
        pen.qCurveTo(points[i], points[(i + 1) % len(points)])
    pen.closePath()


def triangle(pen):
    stroke(pen, [(120, 480), (135, 290), (115, 80)], 60)
    stroke(pen, [(105, 470), (260, 380), (420, 285)], 60)
    stroke(pen, [(425, 295), (270, 180), (100, 88)], 60)
    stroke(pen, [(150, 350), (300, 290), (150, 200)], 90)  # scribbled filling


MARKS = {
    "❯": lambda p: stroke(p, [(115, 545), (240, 440), (385, 300), (255, 190), (110, 55)], 80),
    "⎿": lambda p: stroke(p, [(150, 720), (162, 520), (150, 300), (160, 130), (175, 55),
                               (270, 72), (360, 52), (450, 68)], 42),
    "⏺": lambda p: blot(p, 250, 270, 175),
    "●": lambda p: blot(p, 250, 270, 155),
    "⏵": triangle,
    "▶": triangle,
    "⏸": lambda p: (stroke(p, [(165, 500), (180, 290), (160, 60)], 85),
                    stroke(p, [(335, 510), (320, 280), (338, 70)], 85)),
    "→": lambda p: (stroke(p, [(45, 270), (200, 295), (330, 275), (450, 290)], 45),
                    stroke(p, [(320, 400), (380, 340), (455, 290), (375, 230), (310, 170)], 45)),
}


def add(font, advance: int):
    """Adds the marks as new glyphs of the font."""
    order, cmap = list(font.getGlyphOrder()), font.getBestCmap()
    glyf, hmtx = font["glyf"], font["hmtx"]
    names = {}
    for char, draw in MARKS.items():
        name = cmap.get(ord(char)) or f"mark{ord(char):04X}"
        pen = TTGlyphPen(None)
        draw(pen)
        if name not in order:
            order.append(name)
            font.setGlyphOrder(order)
            glyf.glyphOrder = order
        glyf.glyphs[name] = pen.glyph()
        glyf[name].recalcBounds(glyf)
        hmtx[name] = (advance, glyf[name].xMin)
        names[ord(char)] = name
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap.update(names)
