"""File info from the menu of a card leaves the page below as it is: its plot can be opened afterwards."""
import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from test_listening_bar_skin import holds

SHEET = "String.IsEqual(Window(home).Property(lm.sheet),{})"
CARD = {"title": "Second film", "file": "/films/second.mkv", "streamdetails": {}}


@pytest.fixture
def after_info(area, monkeypatch):
    area.props.update({"p.name": "First film", "p.plot.whole": "The whole plot"})
    monkeypatch.setattr(area.module.xbmcvfs, "Stat", lambda path: SimpleNamespace(st_size=lambda: 5_000_000), raising=False)
    area.module.file_info(CARD)
    return area.props


def test_the_page_keeps_its_plot_and_its_name(after_info):
    assert (after_info["p.name"], after_info["p.plot.whole"]) == ("First film", "The whole plot")


def shown(skin_built, props, sheet):
    """The title and the text of the sheet."""
    library = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml")
    window = ET.parse(skin_built / "xml/Custom_1142_LexMediaSheet.xml")

    def said(text):
        while variable := re.fullmatch(r"\$VAR\[(\w+)\]", text):
            values = library.findall(f"variable[@name='{variable[1]}']/value")
            text = next(value.text for value in values if holds(value.get("condition") or "true", "true", SHEET.format(sheet)))
        return props[re.fullmatch(r"\$INFO\[Window\(home\)\.Property\(lm\.(.+)\)\]", text)[1]]

    group = next(one for one in window.iter("control") if one.find("control[@id='762']") is not None)
    assert holds(group.findtext("visible"), SHEET.format(sheet))
    focus = [way.text for way in window.findall("onload") if holds(way.get("condition") or "true", "true", SHEET.format(sheet))]
    assert "SetFocus(760)" in focus
    return said("$VAR[LM_SheetTitle]"), said(group.findtext("control[@id='762']/label"))


def test_the_sheet_shows_the_file_of_the_card_and_then_the_plot_of_the_page(skin_built, after_info):
    title, text = shown(skin_built, after_info, after_info["sheet"])
    assert title == "Second film" and text.startswith("/films/second.mkv\n")
    assert shown(skin_built, after_info, "text") == ("First film", "The whole plot")
