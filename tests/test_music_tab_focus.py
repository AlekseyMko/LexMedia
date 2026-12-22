import xml.etree.ElementTree as ET
from pathlib import Path


TIMERS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/timers.xml"
FIRST_ENTRY = "String.IsEmpty(Window(home).Property(lm.albums.seen))"
PAGE_PRESENT = "!String.IsEmpty(Window(home).Property(lm.page.path))"
TRACKS_ROOT = "String.IsEqual(Window(home).Property(lm.page.path),plugin://script.lexmedia/tagtracks?group=tracks)"
TRACKS_PAGE = "String.StartsWith(Window(home).Property(lm.page.path),plugin://script.lexmedia/tagtracks?group=tracks&page=)"


def test_albums_timer_returns_from_root_tracks_to_the_tab():
    timer = ET.parse(TIMERS).find("timer[name='lm_albums']")
    tab = next(action for action in timer.findall("onstart") if action.text == "SetFocus(512)")
    assert tab.get("condition") == f"{FIRST_ENTRY} | {TRACKS_ROOT} | {TRACKS_PAGE}"


def test_albums_timer_preserves_nested_and_native_folder_return_to_grid():
    timer = ET.parse(TIMERS).find("timer[name='lm_albums']")
    grid = next(action for action in timer.findall("onstart") if action.text == "SetFocus(50)")
    assert grid.get("condition") == f"!{FIRST_ENTRY} + {PAGE_PRESENT} + ![{TRACKS_ROOT} | {TRACKS_PAGE}]"
