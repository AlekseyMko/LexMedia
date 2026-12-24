import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from builder.areas.home import part_is_there
from builder.assemble import names
from builder.template import fill


HOME = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/home"
ALBUMS_SHOWN = "!String.IsEmpty(Window(home).Property(lm.albums))"
MUSIC_ENABLED = "!Skin.HasSetting(hide_music)"


def shown_when_empty(home, canvas):
    """The condition of the group with the Files button."""
    includes = ET.fromstring(fill((HOME / "includes.xml").read_text(), names(canvas), canvas))
    assert home.findtext(".//control[@id='140']/visible") == "$EXP[lm_home_empty]"
    return includes.findtext("expression[@name='lm_home_empty']")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_home_album_shelf_is_visible_when_its_properties_arrive(canvas):
    root = ET.fromstring(fill((HOME / "windows/Home.xml").read_text(), names(canvas), canvas))
    shelves = [node for node in root.findall(".//include") if node.findtext("param[@name='id']") == "104"]
    assert len(shelves) == 5
    assert all(shelf.findtext("param[@name='shown']") == ALBUMS_SHOWN for shelf in shelves)
    assert all(shelf.findtext("param[@name='flag']") == MUSIC_ENABLED for shelf in shelves)
    assert f"![ {part_is_there(104)} ]" in shown_when_empty(root, canvas)


def test_home_navigation_can_reach_album_shelf_when_properties_arrive():
    assert part_is_there(104) == f"{ALBUMS_SHOWN} + {MUSIC_ENABLED}"


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_radio_without_channels_cannot_block_empty_home_or_trap_focus(canvas):
    root = ET.fromstring(fill((HOME / "windows/Home.xml").read_text(), names(canvas), canvas))
    shelves = [node for node in root.findall(".//include") if node.findtext("param[@name='id']") == "105"]
    assert len(shelves) == 5
    gate = "!Skin.HasSetting(hide_radio) + PVR.HasRadioChannels"
    assert all(shelf.findtext("param[@name='flag']") == gate for shelf in shelves)
    assert part_is_there(105) == f"[Integer.IsGreater(Container(105).NumItems,0) | Container(105).IsUpdating] + {gate}"
    assert f"![ {part_is_there(105)} ]" in shown_when_empty(root, canvas)
