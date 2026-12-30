import xml.etree.ElementTree as ET
from pathlib import Path


TIMERS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/timers.xml"
FIRST_ENTRY = "String.IsEmpty(Window(home).Property(lm.albums.seen))"
NOT_IN_MENU = "String.IsEmpty(Window(home).Property(lm.menu))"
PAGE_PRESENT = "!String.IsEmpty(Window(home).Property(lm.page.path))"
TRACKS_ROOT = "String.IsEqual(Window(home).Property(lm.page.path),plugin://script.lexmedia/tagtracks?group=tracks)"


def test_load_more_puts_the_focus_below_back(skin_built):
    timer = ET.parse(skin_built / "xml/Timers.xml").find("timer[name='lm_music_turned']")
    shown = "[Control.IsVisible({0}) + String.IsEqual(Container({0}).ListItemAbsolute({1}).Property(back),Window(home).Property(lm.music.turned))]"
    focus = {action.text: action.get("condition") for action in timer.findall("onstart") if action.text.startswith("SetFocus")}
    assert focus == {"SetFocus(50,1,absolute)": shown.format(50, 0), "SetFocus(50,2,absolute)": shown.format(50, 1),
                     "SetFocus(51,1,absolute)": shown.format(51, 0), "SetFocus(51,2,absolute)": shown.format(51, 1)}
    assert all(condition in timer.findtext("start") for condition in focus.values())
    assert timer.findall("onstart")[-1].text == "ClearProperty(lm.music.turned,home)"


def test_albums_timer_returns_from_root_tracks_to_the_tab():
    timer = ET.parse(TIMERS).find("timer[name='lm_albums']")
    tab = next(action for action in timer.findall("onstart") if action.text == "SetFocus(512)")
    assert tab.get("condition") == f"{NOT_IN_MENU} + [$EXP[lm_albums_root] + [{FIRST_ENTRY} | {TRACKS_ROOT}]]", "the chip is only there on a tab"


def test_albums_timer_preserves_nested_and_native_folder_return_to_grid(skin_built):
    timer = ET.parse(TIMERS).find("timer[name='lm_albums']")
    grid = next(action for action in timer.findall("onstart") if action.text == "SetFocus(50)")
    assert grid.get("condition") == f"{NOT_IN_MENU} + [[!$EXP[lm_albums_root] + !ControlGroup(8100).HasFocus] | [$EXP[lm_back_from_page] + !$EXP[lm_music_tree]]]", "the player bar keeps the focus it had"
    back = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").find("expression[@name='lm_back_from_page']")
    assert back.text == f"!{FIRST_ENTRY} + {PAGE_PRESENT} + !{TRACKS_ROOT}"
