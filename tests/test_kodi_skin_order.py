"""The list of the libraries belongs to the helper. Its page is in test_manage_libraries."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder import assemble  # noqa: E402
from builder.areas import home, shared  # noqa: E402
from lexmedia import libraries  # noqa: E402


def test_only_the_helper_changes_the_list_of_the_libraries(skin_built):
    """A switch that the skin turns by itself would be unknown to the list, and the next start would turn it back."""
    known = {"library_order", *libraries.SWITCHES, *libraries.printed(libraries.from_settings("", ()), {})}
    written = {(file.name, name) for file in (skin_built / "xml").glob("*.xml")
               for name in re.findall(r"Skin\.(?:ToggleSetting|SetBool|SetString|Reset)\((\w+)", file.read_text(encoding="utf-8")) if name in known}
    assert {file for file, _ in written} == {"Startup.xml"}


def test_a_new_order_loads_nothing_anew(skin_built):
    assert "ReloadSkin" not in (skin_built / "xml/Timers.xml").read_text(encoding="utf-8")
    assert not [file.name for file in (skin_built / "xml").glob("*.xml") if "lm.settings.order" in file.read_text(encoding="utf-8")]


def test_refresh_and_the_dots_of_home_are_no_chips():
    head = home.HEADS["home"]
    assert [button.id for button in head.buttons] == [116, 117]
    (_, chips), = head.sets
    assert [(chip.id, chip.library) for chip in chips] == [*shared.CHIP_PLACES]


def test_every_library_and_entry_has_an_icon():
    assert {name: libraries.ICONS[name] for name in libraries.KINDS} == {"movies": "Movie", "cartoons": "Movie", "shows": "Tv", "music": "MusicNote", "radio": "Radio"}
    for name in ("Podcasts", *libraries.ICONS.values()):
        assert name in assemble.icons()


def test_favourites_is_a_section_with_the_side_menu_and_music_cards(skin_built):
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    assert window.findtext("defaultcontrol") == "50" and window.findtext("views") == "50"
    assert any(item.get("content") == "LM_SideMenu" for item in window.iter("include"))
    panel = window.find(".//control[@id='50']")
    assert panel.get("type") == "panel"
    assert sorted(item.get("content") for item in panel.findall("include")) == [f"LM_MusicGrid_{d}" for d in range(1, 6)]
    assert [action.text for action in panel.findall("onleft")][-1] == "9000"


def test_empty_favourites_show_the_message_instead_of_the_parent_item(skin_built):
    """With no favourites Kodi still lists a ".." item: the panel fades out while the message shows, and stays focusable."""
    window = ET.parse(skin_built / "xml" / "MyFavourites.xml").getroot()
    panel = window.find(".//control[@id='50']")
    message = next(params for params in ({param.get("name"): param.text for param in item.findall("param")} for item in window.iter("include") if item.get("content") == "LM_NothingHere")
                   if params["label"] == "$LOCALIZE[31945]")
    hidden = [node.get("condition") for node in panel.findall("animation") if node.text == "Conditional"]
    assert hidden == [message["visible"]]
    assert panel.find("visible") is None
