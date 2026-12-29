"""Home that was left through its side menu comes back with the focus on its content, not in the folded menu."""
import re
import xml.etree.ElementTree as ET

import pytest
from test_listening_bar_skin import holds as holds_alone
from test_ready_signal import built_timers

OURS = "String.IsEqual(Window(home).Property(lm.profile.name),System.ProfileName)"
HOME, PICK = "Window.IsActive(home)", "SetProperty(lm.home.pick,1,home)"
WAITS_FOR_NOTHING = "String.IsEmpty(Window(home).Property(lm.home.pick))"
NEVER_LEFT = "String.IsEmpty(Window(home).Property(lm.home.row))"
CONTINUE_EMPTY = "String.IsEmpty(Window(home).Property(lm.continue))"
NOT_LISTED = "String.IsEmpty(Window(home).Property(lm.continue.listed))"
NO_ALBUMS = "String.IsEmpty(Window(home).Property(lm.albums))"
ALBUMS_KNOWN = "String.IsEqual(Window(home).Property(lm.albums.listed),1)"
RADIO = "PVR.HasRadioChannels"
MENU = "String.IsEqual(Window(home).Property(lm.menu),open)"


def rows(*kinds):
    """The facts of what the helper says of the rows, from the top: the kind of the libraries of each, "" for one with none that is shown."""
    names = [f"Skin.String(row_{place}_kind)" for place in range(1, 9)]
    return tuple(f"String.IsEqual({name},{kind})" if kind else f"String.IsEmpty({name})" for name, kind in zip(names, (*kinds, *[""] * 8)))


AS_EVER = rows("movies", "movies", "music", "radio", "shows")
ALL_HIDDEN = ("String.IsEmpty(Skin.String(lib_1))", *rows(), *(f"Skin.HasSetting(hide_{name})" for name in ("cartoons", "movies", "music", "radio", "series")))


def holds(condition, *true):
    """In a window that holds the profile that is loaded, see test_home_of_another_profile. The rows stand as ever unless a fact says what is there."""
    return holds_alone(condition, OURS, *(() if any("Skin.String(row_" in fact for fact in true) else AS_EVER), *true)


def left_on(row):
    return f"String.IsEqual(Window(home).Property(lm.home.row),{row})"


def filled(row):
    return f"Integer.IsGreater(Container({row}).NumItems,0)"


def loading(row):
    return f"Container({row}).IsUpdating"


def left(skin_built, *true):
    home = ET.parse(skin_built / "xml/Home.xml").getroot()
    return [way.text for way in home.findall("onunload") if holds(way.get("condition") or "true", "true", *true)]


def done(skin_built, *true):
    """What the timer does, nothing while it waits."""
    timer = built_timers(skin_built)["lm_home_back"]
    if not holds(timer.findtext("start"), HOME, *true):
        return []
    menu = "open" if MENU in true else ""
    return [way.text.replace("$INFO[Window(home).Property(lm.menu)]", menu) for way in timer.findall("onstart") if holds(way.get("condition") or "true", "true", *true)]


def value(skin_built, area, name, *true):
    """What a variable of the includes of an area says, through the variables of the area that it names, None for nothing."""
    includes = ET.parse(skin_built / f"xml/Includes_LexMedia_{area}.xml")
    while (found := includes.find(f"variable[@name='{name}']")) is not None:
        said = next((place.text for place in found.findall("value") if holds(place.get("condition") or "true", "true", *true)), None)
        nested = re.fullmatch(r"\$VAR\[(\w+)\]", said or "")
        if not nested:
            break
        name = nested[1]
    return said


def lands(skin_built, *true):
    """Where the timer puts the focus, or None while it waits."""
    acts = done(skin_built, *true)
    return value(skin_built, "Home", re.fullmatch(r"SetFocus\(\$VAR\[(\w+)\]\)", acts[0])[1], *true) if acts else None


def test_home_left_through_the_menu_asks_for_its_content_again(skin_built):
    assert left(skin_built, "ControlGroup(9000).HasFocus")[-1] == PICK
    assert PICK not in left(skin_built), "from the content Kodi gives the focus back by itself"


@pytest.mark.parametrize(("true", "place"), [
    pytest.param([left_on(103), filled(103)], "103", id="the row it was left on"),
    pytest.param([left_on(103), loading(103)], None, id="the row still comes"),
    pytest.param([left_on(103), NOT_LISTED], None, id="Home has just opened and nothing is asked for yet"),
    pytest.param([left_on(103)], "101,0,absolute", id="the row has gone"),
    pytest.param([left_on(103), filled(103), *rows("movies", "", "music", "radio", "shows"), CONTINUE_EMPTY], "110", id="the row is hidden now"),
    pytest.param([left_on(104), NO_ALBUMS], "101,0,absolute", id="no albums any more"),
    pytest.param([left_on(105), filled(105)], "101,0,absolute", id="no radio any more"),
    pytest.param([left_on(105), filled(105), RADIO], "105", id="the stations"),
    pytest.param([left_on(110)], "110", id="the chips"),
    pytest.param([left_on(110), *ALL_HIDDEN], "116", id="the header without a chip"),
    pytest.param([NEVER_LEFT, CONTINUE_EMPTY, *ALL_HIDDEN], "116", id="never left, without a chip"),
    pytest.param([left_on(103), filled(103), CONTINUE_EMPTY, *ALL_HIDDEN], "116", id="every row is hidden now"),
    pytest.param([NEVER_LEFT, CONTINUE_EMPTY], "110", id="an empty library"),
    pytest.param([left_on(106), WAITS_FOR_NOTHING], None, id="the menu was opened with Left"),
])
def test_the_focus_goes_to_the_place_home_was_left_on_or_the_first_that_is_there(skin_built, true, place):
    assert lands(skin_built, *true) == place


@pytest.mark.parametrize("true", [
    pytest.param([left_on(103), filled(103)], id="the row is there"),
    pytest.param([left_on(103), loading(103)], id="the row still comes"),
    pytest.param([NEVER_LEFT], id="Home was never left"),
])
def test_a_viewer_who_moves_in_the_menu_before_that_keeps_the_focus(skin_built, true):
    """A key unfolds the menu, and every window folds it again when it is left. The timer looks twice a second, and in the picture of the key its
    conditions still say that the menu is folded. The property itself is new at once, and Kodi goes nowhere for a number that does not begin with a digit."""
    focus, forgets = done(skin_built, MENU, *true)
    assert re.match(r"SetFocus\(open\$VAR", focus) and forgets == "ClearProperty(lm.home.pick,home)"
