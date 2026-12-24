"""The title of a page is whole down to the tails of its letters, and what stands below keeps its place."""
import xml.etree.ElementTree as ET

from fontTools.ttLib import TTFont
from builder.template import SCALE

LINE_DP = 40


def test_the_title_of_a_page_has_room_for_the_tails_of_its_last_line(skin_built):
    page = ET.parse(skin_built / "xml" / "Custom_1141_LexMediaPage.xml").getroot()
    font = next(one for one in ET.parse(skin_built / "xml/Font.xml").iter("font") if one.findtext("name") == "lm_display")
    face = TTFont(skin_built / "fonts" / font.findtext("filename"))
    letters = (face["hhea"].ascent - face["hhea"].descent) / face["head"].unitsPerEm * float(font.findtext("size"))
    for lines in (1, 2, 3):
        place = page.find(f".//control[@id='{8310 + lines}']")
        text = place if place.get("type") == "textbox" else place.find("control[@type='textbox']")
        assert float(place.findtext("height")) == lines * LINE_DP * SCALE, "the rest of the page would move"
        assert float(text.findtext("height")) >= (lines - 1) * LINE_DP * SCALE + letters
        assert "lm.p.name.lines" in text.findtext("label")
