"""The title of a page is whole down to the tails of its letters, and what stands below keeps its place."""
import xml.etree.ElementTree as ET

import pytest
from fontTools.ttLib import TTFont

LINE_DP = 40


@pytest.mark.parametrize(("canvas", "scale"), [("xml", 1.5), ("uhd", 3)])
def test_the_title_of_a_page_has_room_for_the_tails_of_its_last_line(skin_built, canvas, scale):
    page = ET.parse(skin_built / canvas / "Custom_1141_LexMediaPage.xml").getroot()
    font = next(one for one in ET.parse(skin_built / "xml/Font.xml").iter("font") if one.findtext("name") == "lm_display")
    face = TTFont(skin_built / "fonts" / font.findtext("filename"))
    letters = (face["hhea"].ascent - face["hhea"].descent) / face["head"].unitsPerEm * float(font.findtext("size")) / 1.5 * scale
    for lines in (1, 2, 3):
        place = page.find(f".//control[@id='{8310 + lines}']")
        text = place if place.get("type") == "textbox" else place.find("control[@type='textbox']")
        assert float(place.findtext("height")) == lines * LINE_DP * scale, "the rest of the page would move"
        assert float(text.findtext("height")) >= (lines - 1) * LINE_DP * scale + letters
        assert "lm.p.name.lines" in text.findtext("label")
