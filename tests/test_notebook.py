import json
import struct
import zlib

import pytest
from fontTools.ttLib import TTFont

from notebook import background, config as c, font, align, installer, marks, profile, theme, window

CYRILLIC = "".join(map(chr, range(0x410, 0x450))) + "\u0401\u0451"
ASCII = "".join(map(chr, range(32, 127)))
EUROPEAN = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻäöüßÄÖÜéèêàçñ"  # Polish, German, French, Spanish


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return TTFont(font.build(tmp_path_factory.mktemp("font") / c.FONT_FILE))


def test_font_covers_supported_languages(built):
    missing = [ch for ch in CYRILLIC + ASCII + EUROPEAN if ord(ch) not in built.getBestCmap()]
    assert not missing


def test_font_is_monospace(built):
    assert {built["hmtx"][g][0] for g in built.getGlyphOrder()} == {c.ADVANCE}
    assert built["post"].isFixedPitch == 1
    assert "GSUB" not in built and "GPOS" not in built


def test_font_name_and_line_height(built):
    assert built["name"].getDebugName(6) == c.FONT_PS
    assert (built["hhea"].ascent, built["hhea"].descent, built["hhea"].lineGap) == (c.ASCENT, c.DESCENT, 0)


def test_cell_is_whole_points():
    assert c.FONT_SIZE * c.ADVANCE % c.UPM == 0
    assert c.FONT_SIZE * (c.ASCENT - c.DESCENT) % c.UPM == 0


@pytest.mark.parametrize("style", c.STYLES)
def test_tile_matches_line_height(style):
    data = background.png(style)
    w, h = struct.unpack(">II", data[16:24])
    assert (w, h) == (background.width_pt() * c.SCALE, c.LINE_H * c.SCALE)
    start = data.index(b"IDAT")
    size = struct.unpack(">I", data[start - 4:start])[0]
    assert len(zlib.decompress(data[start + 4:start + 4 + size])) == h * (1 + w * 3)


def test_grid_has_vertical_lines_and_ruled_has_not():
    x = c.LINE_H * c.SCALE * 3
    assert background.pixel("grid", x, 0) == c.GRID
    assert background.pixel("ruled", x, 0) == c.PAPER
    assert background.pixel("ruled", x, c.line_y(c.FONT_SIZE) * c.SCALE) == c.GRID


def test_unknown_style():
    with pytest.raises(ValueError):
        background.png("dots")


def luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = map(channel, rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("rgb", [c.INK, *(v for i, v in enumerate(c.ANSI) if i != c.HIGHLIGHT)])
def test_colors_readable_on_paper(rgb):
    assert (luminance(c.PAPER) + 0.05) / (luminance(rgb) + 0.05) >= 4.5


def test_profiles_are_separate_from_default():
    doc = profile.document({(s, z): f"/x/{s}-{z}.png" for s in c.STYLES for z in c.SIZES})
    profiles = doc["Profiles"]
    assert len({p["Guid"] for p in profiles}) == len(profiles) == len(c.STYLES) * len(c.SIZES)
    for p in profiles:
        assert p["Name"] != "Default"
        assert p["Dynamic Profile Parent Name"] == "Default"
        assert "Default Bookmark" not in p


def test_install_and_uninstall_touch_only_own_files(tmp_path):
    other = tmp_path / "Library/Application Support/iTerm2/DynamicProfiles/other.json"
    other.parent.mkdir(parents=True)
    other.write_text("{}")
    created = installer.install(tmp_path)
    assert all(p.exists() for p in created)
    doc = json.loads(installer.paths(tmp_path)["profile"].read_text(encoding="utf-8"))
    for p in doc["Profiles"]:
        assert installer.Path(p["Background Image Location"]).exists()
    installer.install(tmp_path)  # reinstalling is safe
    installer.uninstall(tmp_path)
    assert not any(p.exists() for p in created)
    assert other.read_text() == "{}"


@pytest.mark.parametrize("size", c.SIZES)
def test_line_sits_under_text_baseline(size):
    """A 30-row iTerm2 window: the line must follow the baseline of every row."""
    margin, rows, line_h = 2, 30, c.line_h(size)
    height = margin * 2 + rows * line_h
    baseline = margin + size * c.ASCENT // c.UPM
    line = (height % line_h + c.line_y(size)) % line_h
    assert 0 <= line - baseline % line_h - c.DROP <= 1


def test_glyphs_stay_inside_the_cell(built):
    outside = [name for name in built.getGlyphOrder()
               if (g := built["glyf"][name]).numberOfContours > 0
               and (g.yMin < c.DESCENT or g.yMax > c.ASCENT)]
    assert not outside


def test_text_readable_on_message_highlight():
    assert (luminance(c.ANSI[c.HIGHLIGHT]) + 0.05) / (luminance(c.ANSI[0]) + 0.05) >= 7


def test_theme_restore_changes_only_the_theme(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text('{\n  "a": [1],\n  "theme": "light"\n}\n')
    assert theme.restore(settings, "dark")
    assert settings.read_text() == '{\n  "a": [1],\n  "theme": "dark"\n}\n'


def test_theme_restore_keeps_a_theme_chosen_by_hand(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text('{"theme": "dark-ansi"}')
    assert not theme.restore(settings, "dark")
    assert settings.read_text() == '{"theme": "dark-ansi"}'


def test_window_is_the_iterm_one_typed_in_last():
    env = "TERM_PROGRAM=iTerm.app ITERM_SESSION_ID={} ITERM_PROFILE=Hotkey Window LANG=C"
    processes = [("ttys000", "claude " + env.format("a")),
                 ("ttys001", "/x/claude " + env.format("b")),
                 ("ttys002", "claude " + env.format("job") + " CLAUDE_JOB_DIR=/j"),
                 ("ttys003", "claude TERM_PROGRAM=Apple_Terminal"),
                 ("ttys004", "zsh " + env.format("shell"))]
    times = {"ttys000": 2, "ttys001": 1}
    assert window.pick(processes, times.get) == {"tty": "ttys000", "id": "a", "profile": "Hotkey Window"}
    assert window.pick(processes[2:], times.get) is None


def test_offset_follows_window_height():
    assert align.offset(20, 2 + 25 * 30 + 2) == c.line_y(20)  # a regular window
    assert align.offset(20, 622) == 23 + c.DROP  # measured on a screenshot of a hotkey window


def test_apply_points_the_profile_at_a_shifted_tile(tmp_path):
    installer.install(tmp_path)
    assert align.apply(tmp_path, "ruled", 20, 622)
    assert not align.apply(tmp_path, "ruled", 20, 622)
    doc = json.loads(installer.paths(tmp_path)["profile"].read_text(encoding="utf-8"))
    images = [p["Background Image Location"] for p in doc["Profiles"]]
    assert sum(i.endswith(f"ruled-20-y{23 + c.DROP}.png") for i in images) == 1
    installer.uninstall(tmp_path)
    assert not (tmp_path / "Library/Application Support/claude-notebook").exists()


@pytest.mark.parametrize("digit", "0123456789")
def test_figures_stand_on_the_line(built, digit):
    glyph = built["glyf"][built.getBestCmap()[ord(digit)]]
    assert glyph.yMin >= -15 and 690 <= glyph.yMax <= 710


@pytest.mark.parametrize("char", marks.MARKS)
def test_marks_are_in_the_font(built, char):
    glyph = built["glyf"][built.getBestCmap()[ord(char)]]
    assert glyph.numberOfContours > 0 and c.DESCENT <= glyph.yMin < glyph.yMax <= c.ASCENT
