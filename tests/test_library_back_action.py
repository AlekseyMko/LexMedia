"""Back that comes as an action (Kodi's own keys, a gamepad, a phone) takes the same steps on the library page as the Back key of LexMedia.

The key gives the focus to the step 9990. An action reaches only the ways back of the control with the focus, and the page closes when it has none."""
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds

from builder.check import FOCUSABLE

KEYS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/library/keymap.xml"
NEVER_FOCUSED = "8160"
HERE = "Window.IsActive(1140)"


def prop(name, value=None):
    return f"String.IsEmpty(Window(home).Property(lm.{name}))" if value is None else f"String.IsEqual(Window(home).Property(lm.{name}),{value})"


NOT_IN_BAR = (HERE, prop("bar.in"))
MENU, UP = "SetFocus(9000)", ["SetFocus($VAR[LM_FolderWait])", "NotifyAll(script.lexmedia,folder_up)"]
FOLDERS = "String.IsEqual(Skin.String(library_tab),folders)"
STATES = {
    "menu open": ((*NOT_IN_BAR, prop("menu", "open"), prop("at", "grid")), ["ActivateWindow(Home)"]),
    "long grid": ((*NOT_IN_BAR, prop("at", "grid")), ["SetFocus(50,0,absolute)", "SetFocus(302)"]),
    "top of the grid": ((*NOT_IN_BAR, prop("at", "grid"), "Container(50).Row(0)"), [MENU]),
    "long grid without quick jumps": ((*NOT_IN_BAR, prop("at", "grid"), "Skin.HasSetting(no_quick_jumps)"), [MENU]),
    "chips": ((*NOT_IN_BAR, prop("at", "header")), [MENU]),
    "letters": ((*NOT_IN_BAR, prop("at", "rail")), ["NotifyAll(script.lexmedia,rail_out)"]),
    "folders": ((*NOT_IN_BAR, prop("at", "tree")), ["SetFocus(55,0,absolute)", "SetFocus(302)"]),
    "first folder": ((*NOT_IN_BAR, prop("at", "tree"), "Integer.IsEqual(Container(55).CurrentItem,1)"), [MENU]),
    "inside a folder": ((*NOT_IN_BAR, FOLDERS, prop("at", "grid")), ["SetFocus(50,0,absolute)", "SetFocus(9980)"]),
    "top of a folder": ((*NOT_IN_BAR, FOLDERS, prop("at", "grid"), "Container(50).Row(0)"), UP),
    "a folder without quick jumps": ((*NOT_IN_BAR, FOLDERS, prop("at", "grid"), "Skin.HasSetting(no_quick_jumps)"), UP),
    "header of a folder": ((*NOT_IN_BAR, FOLDERS, prop("at", "header")), UP),
    "first level of the folders": ((*NOT_IN_BAR, FOLDERS, prop("at", "header"), prop("folder.at")), [MENU]),
    "tree after a folder": ((*NOT_IN_BAR, FOLDERS, prop("at", "header"), "Skin.HasSetting(folder_tree)"), [MENU]),
    "tab of genres":((*NOT_IN_BAR, prop("at", "genres")), ["SetFocus(70,0,absolute)", "SetFocus(302)"]),
    "tab of playlists": ((*NOT_IN_BAR, prop("at", "playlists")), [MENU]),
    "empty library": ((*NOT_IN_BAR, prop("at", "header"), "String.IsEmpty(Skin.String(library_tab))", prop("lettered")), [MENU]),
    "bar": ((HERE, "Player.HasAudio", prop("at", "grid")), ["SetFocus($INFO[Window(home).Property(lm.before.bar)])"]),
}


@pytest.fixture(scope="module")
def controls(skin_built):
    page = window(skin_built, "Custom_1140_LexMediaLibrary.xml")
    return {one.get("id"): one for one in page.iter("control") if one.get("type") in FOCUSABLE and one.get("id") != NEVER_FOCUSED}


def ways(control, tag, *true):
    return [way.text for way in control.findall(tag) if holds(way.get("condition") or "true", "true", *true)]


def focused(controls, number, *true):
    """What is done once this control gets the focus."""
    done = []
    for way in ways(controls[number], "onfocus", *true):
        done += focused(controls, "9990", *true) if way == "SetFocus(9990)" else [way]
    return done


def back(controls, number, *true):
    """Kodi does the actions of a control's way back, then goes to the first control it names. Without one it closes the window."""
    found = ways(controls[number], "onback", *true)
    to = next((way for way in found if way.isdigit()), None)
    return [way for way in found if not way.isdigit()] + (focused(controls, to, *true) if to else ["the page closes"])


def test_every_control_of_the_library_steps_back(controls):
    assert {"50", "55", "60", "70", "75", "121", "122", "302", "303", "305", "308", "311", "312", "313", "314", "315", "9980","991", "992", "5600", "5616", "8000", "8008", "9001", "9009", "9010", "9025",
            "9990"} <= set(controls)
    assert not [number for number in controls if "the page closes" in back(controls, number, *NOT_IN_BAR)]


@pytest.mark.parametrize("state", STATES)
def test_the_action_does_what_the_key_does(controls, state):
    true, wanted = STATES[state]
    keys = ET.parse(KEYS).find("window1140/keyboard")
    assert {keys.findtext(key) for key in ("browser_back", "escape", "backspace")} == {"SetFocus(9990)"}
    assert focused(controls, "9990", *true) == wanted
    assert not {number: does for number in controls if (does := back(controls, number, *true)) != wanted}
