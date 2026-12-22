import sys
from pathlib import Path

import pytest
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder import fonts  # noqa: E402

SCRIPTS = {
    "Japanese": "日本語ラルク", "Chinese": "中文红豆", "Korean": "한국어", "Thai": "ไทย", "Arabic": "العربية", "Hebrew": "עברית",
    "Devanagari": "हिन्दी", "Armenian": "Հայերեն", "Georgian": "ქართული", "Ethiopic": "አማርኛ", "Khmer": "ខ្មែរ", "Lao": "ລາວ",
    "Myanmar": "မြန်မာ", "Sinhala": "සිංහල", "Tibetan": "བོད་ཡིག", "Tamil": "தமிழ்", "Bengali": "বাংলা", "Symbols": "☀★♥♫✈→∑",
}


@pytest.fixture(scope="module", params=fonts.FACES)
def face(request):
    return request.param, TTFont(fonts.merged(request.param)), TTFont(SKIN / f"src/fonts/NotoSans-{request.param}.ttf")


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_script_has_glyphs(face, script):
    cmap = face[1].getBestCmap()
    assert [char for char in SCRIPTS[script] if ord(char) not in cmap] == []


def test_latin_cyrillic_and_greek_are_noto_sans(face):
    _, merged, noto = face
    merged_map, noto_map = merged.getBestCmap(), noto.getBestCmap()
    merged_set, noto_set = merged.getGlyphSet(), noto.getGlyphSet()
    assert all(code in merged_map for code in noto_map)
    different = []
    for code, name in noto_map.items():
        if code == fonts.CURSOR:
            continue
        ours, theirs = DecomposingRecordingPen(merged_set), DecomposingRecordingPen(noto_set)
        merged_set[merged_map[code]].draw(ours)
        noto_set[name].draw(theirs)
        if ours.value != theirs.value or merged["hmtx"][merged_map[code]] != noto["hmtx"][name]:
            different.append(hex(code))
    assert different == []


def test_the_bar_is_drawn_as_a_text_cursor(face):
    """Kodi puts the character | into an input field as its cursor."""
    _, merged, noto = face
    cursor, bar = (font["glyf"][font.getBestCmap()[fonts.CURSOR]] for font in (merged, noto))
    capital = merged["glyf"][merged.getBestCmap()[ord("F")]]
    assert capital.yMin - cursor.yMin == cursor.yMax - capital.yMax > 0
    assert cursor.xMax - cursor.xMin == bar.xMax - bar.xMin
    advance, left = merged["hmtx"][merged.getBestCmap()[fonts.CURSOR]]
    assert left == advance - cursor.xMax == fonts.CURSOR_ROOM
    assert advance < noto["hmtx"][noto.getBestCmap()[fonts.CURSOR]][0] / 2


def test_line_metrics_and_box_are_pinned(face):
    _, merged, noto = face
    for table, fields in (("hhea", ("ascent", "descent", "lineGap")), ("head", ("xMin", "yMin", "xMax", "yMax", "unitsPerEm")),
                          ("OS/2", ("sTypoAscender", "sTypoDescender", "usWinAscent", "usWinDescent"))):
        assert {field: getattr(merged[table], field) for field in fields} == {field: getattr(noto[table], field) for field in fields}


def test_font_has_a_name_of_its_own_and_nothing_above_the_basic_plane(face):
    _, merged, _ = face
    assert merged["name"].getDebugName(1) == "LexMedia Sans"
    assert "Noto Sans" not in merged["name"].getDebugName(4)
    assert merged["maxp"].numGlyphs <= 65535
    assert max(merged.getBestCmap()) <= 0xFFFF


def test_notice_names_the_licence():
    text = fonts.notice()
    assert "SIL Open Font License" in text and "Adobe" in text and "Noto Project Authors" in text
