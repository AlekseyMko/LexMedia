"""An empty library offers Files, and the focus finds it there and leaves it when the library fills."""
import re
import xml.etree.ElementTree as ET

import pytest
from test_home_focus_after_menu import ALBUMS_KNOWN, CONTINUE_EMPTY, HOME, NEVER_LEFT, NO_ALBUMS, NOT_LISTED, WAITS_FOR_NOTHING, filled, holds, lands, left_on, loading
from test_ready_signal import built_timers, pending_condition, source_timers

EMPTY = (CONTINUE_EMPTY, NO_ALBUMS, ALBUMS_KNOWN)
FIRST_CHIP = ("Control.HasFocus(111)", "String.IsEmpty(Skin.String(library_order))")
FRESH = ("String.IsEmpty(Window(home).Property(lm.row))", "String.IsEmpty(Window(home).Property(lm.home.moved))")
LIBRARY = "Window.IsActive(1140)"
BROWSE, FILMS = "String.IsEmpty(Skin.String(library_tab))", "String.IsEmpty(Skin.String(library))"
FILTERED = "String.IsEmpty(Window(home).Property(lm.filters.movies))"
NO_LETTER = "String.IsEmpty(Window(home).Property(lm.lettered))"


def value(skin_built, area, name, *true):
    found = next(one for one in ET.parse(skin_built / f"xml/Includes_LexMedia_{area}.xml").iter("variable") if one.get("name") == name)
    return next((place.text for place in found.findall("value") if holds(place.get("condition") or "true", "true", *true)), None)


def goes_to(skin_built, area, action, *true):
    """Where SetFocus leads: a control or what a variable says."""
    target = re.fullmatch(r"SetFocus\((.*)\)", action)[1]
    name = re.fullmatch(r"\$VAR\[(\w+)\]", target)
    return value(skin_built, area, name[1], *true) if name else target


def pill(window, ident):
    return next({one.get("name"): one.text for one in item.findall("param")} for item in window.iter("include")
                if item.get("content") == "LM_StatePill" and item.findtext("param[@name='id']") == ident)


def test_empty_home_has_a_button_that_opens_files(skin_built):
    home = ET.parse(skin_built / "xml/Home.xml").getroot()
    button = pill(home.find(".//control[@id='5000']/control[@id='140']"), "141")  # Right from the side menu goes to 5000
    assert (button["label"], button["icon"], button["click"]) == ("$LOCALIZE[744]", "lexmedia/icons/Folder.png", "NotifyAll(script.lexmedia,files)")


def test_the_button_is_on_the_way_down_from_the_chips_and_back_up(skin_built):
    assert value(skin_built, "Home", "LM_HomeBelow_110", *EMPTY) == "141"
    assert value(skin_built, "Home", "LM_HomeBelow_110", *EMPTY, filled(103)) == "103"
    assert pill(ET.parse(skin_built / "xml/Home.xml").getroot(), "141")["up"] == "110"


@pytest.mark.parametrize("true, place", [
    pytest.param([*EMPTY], "141", id="nothing is there"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS], None, id="the albums are not looked at yet"),
    pytest.param([*EMPTY, NOT_LISTED], None, id="the films to continue are not looked at yet"),
    pytest.param([*EMPTY, loading(103)], None, id="the films still come"),
    pytest.param([*EMPTY, filled(103)], None, id="there are films"),
    pytest.param([filled(101)], "101,0,absolute", id="a film to continue"),
])
def test_the_first_focus_of_an_empty_home_is_the_button(skin_built, true, place):
    timer = built_timers(skin_built)["lm_first_focus"]
    if not holds(timer.findtext("start"), HOME, *FRESH, *FIRST_CHIP, *true):
        assert place is None
        return
    assert goes_to(skin_built, "Home", timer.findtext("onstart"), *true) == place


def test_the_first_focus_does_not_come_back_from_a_chip(skin_built):
    moved = [HOME, *FIRST_CHIP, *EMPTY, FRESH[1]]
    timer = source_timers()["lm_first_focus"]
    assert not holds(timer.findtext("start"), *moved) and not holds(pending_condition(timer), *moved)
    button = pill(ET.parse(skin_built / "xml/Home.xml").getroot(), "141")
    shared = next(one for one in ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").iter("include") if one.get("name") == "LM_StatePill")
    focused = [button.get(one.text[7:-1]) for one in shared.iter("onfocus") if one.text.startswith("$PARAM[")]
    assert focused == ["SetProperty(lm.row,141,home)", "SetProperty(lm.home.row,141,home)"]


@pytest.mark.parametrize("true, place", [
    pytest.param([left_on(141), *EMPTY], "141", id="left on the button"),
    pytest.param([left_on(110), *EMPTY], "110", id="left on the chips"),
    pytest.param([NEVER_LEFT, *EMPTY], "141", id="never left"),
    pytest.param([left_on(141), CONTINUE_EMPTY, filled(103)], "110", id="films have come"),
    pytest.param([left_on(141), *EMPTY, WAITS_FOR_NOTHING], None, id="the menu was opened with Left"),
])
def test_home_comes_back_to_the_button(skin_built, true, place):
    assert lands(skin_built, *true) == place


@pytest.mark.parametrize("true, place", [
    pytest.param([*EMPTY], None, id="still empty"),
    pytest.param([*EMPTY, loading(102), loading(103)], None, id="Kodi looks again"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103)], "103", id="films have come"),
])
def test_the_focus_leaves_the_button_with_it(skin_built, true, place):
    timer = built_timers(skin_built)["lm_home_focus"]
    moves = holds(timer.findtext("start"), HOME, "Control.HasFocus(141)", *true)
    assert moves == (place is not None) and holds(timer.findtext("stop"), HOME, "Control.HasFocus(141)", *true) != moves
    if moves:
        assert goes_to(skin_built, "Home", timer.findtext("onstart"), *true) == place
