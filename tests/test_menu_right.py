"""Right in the side menu leads into the content of the window, in every window that has the menu."""
import xml.etree.ElementTree as ET

import pytest
from test_kodi_skin_next_episode import window

from builder.areas.shared import MENU_PLACES
from builder.check import FOCUSABLE

ENTRIES = {"9001", "9002", "9006", "9009", "9010", *(str(number) for number, _ in MENU_PLACES)}


@pytest.fixture(scope="module")
def windows(skin_built):
    files = [file.name for file in sorted((skin_built / "xml").glob("*.xml")) if ET.parse(file).getroot().tag == "window"]
    built = {name: window(skin_built, name) for name in files}
    return {name: tree for name, tree in built.items() if tree.find(".//control[@id='9009']") is not None}


def test_right_leads_into_the_content_of_every_window(windows):
    assert {"Home.xml", "FileManager.xml", "Settings.xml", "MyMusicNav.xml", "Custom_1140_LexMediaLibrary.xml", "Custom_1144_LexMediaEdit.xml"} <= set(windows)
    lost = []
    for name, tree in windows.items():
        menu = tree.find(".//control[@id='9000']")
        inside = set(menu.iter("control"))
        content = {one.get("id"): one for one in tree.iter("control") if one not in inside and one.get("id")}
        entries = [one for one in menu.iter("control") if one.get("id") in ENTRIES]
        assert {one.get("id") for one in entries} == ENTRIES
        for entry in entries:
            to = [way.text for way in entry.findall("onright") if way.text.isdigit()]
            if len(to) != 1 or to[0] not in content or not any(one.get("type") in FOCUSABLE for one in content[to[0]].iter("control")):
                lost.append((name, entry.get("id"), to))
    assert not lost


@pytest.mark.parametrize("name", ["Custom_1143_LexMediaPlaylist.xml", "Custom_1144_LexMediaEdit.xml"])
def test_right_leads_to_all_of_the_content_where_a_part_of_it_can_be_empty(windows, name):
    """The rows of the editor are gone when a title could not be read, and a playlist remembers its row only as a whole."""
    menu = windows[name].find(".//control[@id='9000']")
    assert {way.text for one in menu.iter("control") if one.get("id") in ENTRIES for way in one.findall("onright") if way.text.isdigit()} == {"5000"}
