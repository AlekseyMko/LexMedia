"""An empty library offers Files, and the focus finds it there and leaves it when the library fills."""
import re
import xml.etree.ElementTree as ET

import pytest
from test_home_focus_after_menu import ALBUMS_KNOWN, ALL_HIDDEN, CONTINUE_EMPTY, HOME, NEVER_LEFT, NO_ALBUMS, NOT_LISTED, RADIO, WAITS_FOR_NOTHING, filled, holds, lands, left_on, loading, rows, value
from test_ready_signal import built_timers, pending_condition, source_timers

EMPTY = (CONTINUE_EMPTY, NO_ALBUMS, ALBUMS_KNOWN)
WAITS, NOWHERE, BUTTON_SEEN = "Control.HasFocus(5291)", "String.IsEmpty(System.CurrentControlID)", "Control.IsVisible(140)"
FRESH = ("String.IsEmpty(Window(home).Property(lm.row))", "String.IsEmpty(Window(home).Property(lm.home.moved))")
LIBRARY = "Window.IsActive(1140)"
BROWSE, FILMS = "String.IsEmpty(Skin.String(library_tab))", "String.IsEmpty(Skin.String(library))"
NO_FILTER = "String.IsEmpty(Window(home).Property(lm.filters.movies))"
NO_LETTER = "String.IsEmpty(Window(home).Property(lm.lettered))"
NOTHING_HELD = "String.IsEmpty(Window(home).Property(lm.held.movies))"
NO_FILMS = (BROWSE, FILMS, NO_FILTER, NO_LETTER)
CHIPS, PILL_SEEN = "ControlGroup(5110).HasFocus", "Control.IsVisible(992)"
LOST_ROW, LOST_GRID = "Skin.TimerIsRunning(lm_home_lost)", "Skin.TimerIsRunning(lm_library_lost)"


def goes_to(skin_built, area, action, *true):
    """Where SetFocus leads: a control or what a variable says."""
    target = re.fullmatch(r"SetFocus\((.*)\)", action)[1]
    while name := re.fullmatch(r"\$VAR\[(\w+)\]", target):
        target = value(skin_built, area, name[1], *true)
    return target


def pill(window, ident):
    return next({one.get("name"): one.text for one in item.findall("param")} for item in window.iter("include")
                if item.get("content") == "LM_FilesPill" and item.findtext("param[@name='id']") == ident)


def shared(skin_built, name):
    return ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").find(f"include[@name='{name}']")


def given(include):
    return {one.get("name"): one.text for one in include.findall("param")}


def test_the_button_opens_files(skin_built):
    params = given(shared(skin_built, "LM_FilesPill").find("definition/include[@content='LM_StatePill']"))
    assert (params["label"], params["icon"], params["click"]) == ("$LOCALIZE[744]", "lexmedia/icons/Folder.png", "NotifyAll(script.lexmedia,files)")


@pytest.mark.parametrize("window, ident", [("Home", "141"), ("Custom_1140_LexMediaLibrary", "992"), ("Custom_1140_LexMediaLibrary", "991"), ("Custom_1141_LexMediaPage", "990"),
                                           ("Custom_1171_LexMediaLiveTv", "1171"), ("Custom_1171_LexMediaLiveTv", "1172")])
def test_a_button_of_an_empty_page_is_a_pill_as_wide_as_its_text_in_the_middle(skin_built, window, ident):
    parents = {child: parent for parent in ET.parse(skin_built / f"xml/{window}.xml").getroot().iter() for child in parent}
    use = next(one for one in parents if one.tag == "include" and one.findtext("param[@name='id']") == ident and one.get("content") in ("LM_FilesPill", "LM_StatePill"))
    pill = shared(skin_built, "LM_StatePill")
    params = {**given(pill), **given(use)}
    row = pill.find("definition/control")
    assert (row.get("type"), row.findtext("orientation"), row.findtext("align")) == ("grouplist", "horizontal", "center")
    assert (row.findtext("left"), row.findtext("width"), row.findtext("top")) == ("$PARAM[left]", "$PARAM[width]", "$PARAM[top]")
    middle = {float(text.findtext("left")) + float(text.findtext("width")) / 2 for text in parents[use].findall("control[@type='label']")}
    assert middle == {float(params["left"]) + float(params["width"]) / 2}, "under the middle of the text above it"
    chip, = row.findall("include[@content='LM_IconChip']")
    assert "primaryRest" in given(chip)["tint"]
    assert shared(skin_built, "LM_IconChip").findtext(".//control[@type='button']/width") == "auto"


def test_empty_home_has_a_button_that_opens_files(skin_built):
    home = ET.parse(skin_built / "xml/Home.xml").getroot()
    assert pill(home.find(".//control[@id='5000']/control[@id='140']"), "141")  # Right from the side menu goes to 5000


def test_the_button_is_on_the_way_down_from_the_chips_and_back_up(skin_built):
    assert value(skin_built, "Home", "LM_HomeBelow_110", *EMPTY) == "141"
    assert value(skin_built, "Home", "LM_HomeBelow_110", *EMPTY, filled(103)) == "103"
    up = pill(ET.parse(skin_built / "xml/Home.xml").getroot(), "141")["up"]
    assert goes_to(skin_built, "Home", up, *EMPTY) == "110"
    assert goes_to(skin_built, "Home", up, *EMPTY, *ALL_HIDDEN) == "116"


ORDERS = [(), *((f"String.IsEqual(Skin.String(library_order),{digits})", f"String.StartsWith(Skin.String(library_order),{digits[0]})") for digits in ("1342", "2134", "3142", "4213"))]
CARTOONS_HIDDEN = "Skin.HasSetting(hide_cartoons)"


@pytest.mark.parametrize("order", ORDERS, ids=lambda order: order[0][-5:-1] if order else "no order")
@pytest.mark.parametrize("true, place", [
    pytest.param([*EMPTY, BUTTON_SEEN], "141", id="nothing is there"),
    pytest.param([*EMPTY], None, id="the button is not drawn yet, and Kodi gives no focus to what is not seen"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS], None, id="the albums are not looked at yet"),
    pytest.param([*EMPTY, NOT_LISTED, BUTTON_SEEN], None, id="the films to continue are not looked at yet"),
    pytest.param([NO_ALBUMS, filled(103)], None, id="there is a film to continue, and its row does not hold it yet"),
    pytest.param([*EMPTY, loading(103)], None, id="the films still come"),
    pytest.param([*EMPTY, filled(103)], "110", id="there are films"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103)], "110", id="there are films, whatever the albums say"),
    pytest.param([CONTINUE_EMPTY, ALBUMS_KNOWN, filled(104)], "110", id="there are albums"),
    pytest.param([filled(101)], "101,0,absolute", id="a film to continue"),
    pytest.param([filled(101), CARTOONS_HIDDEN], "101,0,absolute", id="the first library is hidden, a film to continue"),
    pytest.param([*EMPTY, filled(103), CARTOONS_HIDDEN], "110", id="the first library is hidden, nothing to continue"),
    pytest.param([*EMPTY, BUTTON_SEEN, CARTOONS_HIDDEN], "141", id="the first library is hidden, nothing is there"),
    pytest.param([filled(101), *ALL_HIDDEN], "101,0,absolute", id="all are hidden, a film to continue"),
    pytest.param([CONTINUE_EMPTY, ALBUMS_KNOWN, filled(103), BUTTON_SEEN, *ALL_HIDDEN], "141", id="all are hidden, nothing to continue"),
])
def test_the_first_focus_waits_in_the_header_until_its_place_is_known(skin_built, true, place, order):
    timer = built_timers(skin_built)["lm_first_focus"]
    known = [HOME, *FRESH, WAITS, *order, *true]
    assert holds(pending_condition(source_timers()["lm_first_focus"]), *known), "a key would not land where the screen shows"
    assert holds(timer.findtext("start"), *known) == (place is not None)
    if place:
        assert goes_to(skin_built, "Home", timer.findtext("onstart"), *known) == place


@pytest.mark.parametrize("elsewhere", ["Control.HasFocus(151)", "Control.HasFocus(152)", "Control.HasFocus(116)", "Control.HasFocus(9001)", "Control.HasFocus(8000)"])
def test_a_viewer_who_has_left_the_first_place_is_not_taken_from_where_he_is(skin_built, elsewhere):
    timer = source_timers()["lm_first_focus"]
    known = [HOME, *FRESH, elsewhere, filled(101)]
    assert not holds(timer.findtext("start"), *known) and not holds(pending_condition(timer), *known)


def test_the_first_place_shows_nothing_so_the_side_menu_gives_it_back_unspent(skin_built):
    """Right from the side menu leads to the control that had the focus: the first focus is still to come there."""
    moved = built_timers(skin_built)["lm_home_moved"].findtext("start")
    assert not holds(moved, HOME, *FRESH, "ControlGroup(9000).HasFocus", "Control.HasFocus(9001)")
    assert not holds(moved, HOME, *FRESH, CHIPS, WAITS)
    assert holds(moved, HOME, *FRESH, CHIPS, "Control.HasFocus(151)") and holds(moved, HOME, *FRESH, CHIPS, "Control.HasFocus(116)")


def opens(skin_built, *true):
    """What the window does as it opens."""
    home = ET.parse(skin_built / "xml/Home.xml").getroot()
    return [way.text for way in home.findall("onload") if holds(way.get("condition") or "true", "true", *true)]


def test_the_focus_waits_in_the_header_only_when_home_opens_for_the_first_time(skin_built):
    """Kodi gives the focus to the default control before that: a row that still loads can take it, and says so only after the actions of the window.
    So the place itself takes that back when the focus comes to it, and not when the pointer passes it later."""
    new = "String.IsEmpty(Window(home).Property(lm.home.opened))"
    assert "SetFocus(5291)" in opens(skin_built, new) and not [action for action in opens(skin_built, *FRESH) if action.startswith("SetFocus")]
    header = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").find("include[@name='LM_Header_home']")
    ways = header.find("control[@id='5291']").findall("onfocus")
    assert [way.text for way in ways] == ["ClearProperty(lm.row,home)", "ClearProperty(lm.home.row,home)", "ClearProperty(lm.home.moved,home)", "SetProperty(lm.home.opened,1,home)"]
    assert all(holds(way.get("condition"), "true", new) and not holds(way.get("condition"), "true", *FRESH) for way in ways)


def test_the_first_focus_does_not_come_back_from_a_chip(skin_built):
    moved = [HOME, WAITS, *EMPTY, BUTTON_SEEN, FRESH[1]]
    timer = source_timers()["lm_first_focus"]
    assert not holds(timer.findtext("start"), *moved) and not holds(pending_condition(timer), *moved)
    button = pill(ET.parse(skin_built / "xml/Home.xml").getroot(), "141")
    passed = given(shared(skin_built, "LM_FilesPill").find("definition/include"))
    focused = [button.get(passed[one.text[7:-1]][7:-1]) for one in shared(skin_built, "LM_StatePill").iter("onfocus") if one.text.startswith("$PARAM[")]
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


def library(skin_built):
    return ET.parse(skin_built / "xml/Custom_1140_LexMediaLibrary.xml").getroot()


@pytest.mark.parametrize("true, icon, files", [
    pytest.param([*NO_FILMS], "Movie", True, id="no films"),
    pytest.param([BROWSE, "String.IsEqual(Skin.String(library),shows)", NO_FILTER.replace("movies", "shows"), NO_LETTER], "Tv", True, id="no shows"),
    pytest.param([BROWSE, FILMS, NO_LETTER], "FilterAlt", False, id="a filter hides them"),
    pytest.param([BROWSE, FILMS, NO_FILTER], "FilterAlt", False, id="no film under the letter"),
    pytest.param(["String.IsEqual(Skin.String(library_tab),collections)", FILMS, NO_FILTER, NO_LETTER], "Collections", False, id="no collections"),
    pytest.param([*NO_FILMS, loading(50)], None, False, id="Kodi still looks"),
    pytest.param([*NO_FILMS, filled(50)], None, False, id="there are films"),
])
def test_a_library_shows_a_filter_only_when_there_is_one_and_files_when_it_is_empty(skin_built, true, icon, files):
    window = library(skin_built)
    empty = next(group for group in window.iter("control") if any(one.text == "$VAR[LM_EmptyIcon]" for one in group.findall("control/texture")))
    button = pill(empty, "992")
    assert holds(empty.findtext("visible"), LIBRARY, *true) == (icon is not None)
    assert holds(button["visible"], *true) == files
    if icon:
        shown = value(skin_built, "Library", "LM_EmptyIcon", *true)
        if shown == "$VAR[LM_LibraryIcon]":
            shown = value(skin_built, "Library", "LM_LibraryIcon", *true)
        assert shown == f"lexmedia/icons/{icon}.png"


@pytest.mark.parametrize("true, place", [([], "992"), ([filled(50)], "50,0,absolute"), ([loading(50)], "50,0,absolute")])
def test_down_from_the_head_of_a_library_reaches_files(skin_built, true, place):
    known = [*NO_FILMS, *true]
    shared = ET.parse(skin_built / "xml/Includes_LexMedia_Shared.xml").getroot()
    chips = shared.findall("include[@name='LM_Header_video']/control[@id='310']/include")
    assert {goes_to(skin_built, "Library", given(chip)["below"], *known) for chip in chips} == {place}
    assert pill(library(skin_built), "992")["up"] == "302"


@pytest.mark.parametrize("true, moves", [([], False), ([loading(50)], False), ([filled(50)], True)])
def test_the_focus_goes_from_files_to_the_films_that_have_come(skin_built, true, moves):
    timer = built_timers(skin_built)["lm_library_filled"]
    known = [LIBRARY, "Control.HasFocus(992)", *NO_FILMS, *true]
    assert holds(timer.findtext("start"), *known) == moves and holds(timer.findtext("stop"), *known) != moves
    assert timer.findtext("onstart") == "SetFocus(50,0,absolute)"


@pytest.mark.parametrize("true, place", [
    pytest.param([filled(50), PILL_SEEN], None, id="there are films"),
    pytest.param([NOTHING_HELD, PILL_SEEN], "992", id="all films have gone"),
    pytest.param([NOTHING_HELD], None, id="the button is not there yet, and Kodi gives no focus to what is not seen"),
    pytest.param([PILL_SEEN], None, id="Kodi has not brought the films again yet"),
    pytest.param([NOTHING_HELD, PILL_SEEN, loading(50)], None, id="Kodi still looks"),
])
def test_the_focus_goes_from_the_empty_grid_to_files(skin_built, true, place):
    timer = built_timers(skin_built)["lm_library_emptied"]
    known = [LIBRARY, "ControlGroup(310).HasFocus", *NO_FILMS, *true]
    assert not holds(timer.findtext("start"), *known), "the viewer went to the head"
    known.append(LOST_GRID)
    moves = holds(timer.findtext("start"), *known)
    assert moves == (place is not None) and holds(timer.findtext("stop"), *known) != moves
    assert timer.findtext("onstart") == "SetFocus(992)"


def taken_from(timers, held, lost, group, *true):
    """Whether the timer of the focus on a list tells, as it ends, that the list has gone, and whether that is remembered while the focus is where Kodi put it."""
    assert holds(timers[held].findtext("stop"), *true)
    told = [way.text for way in timers[held].findall("onstop") if holds(way.get("condition"), *true)] == [f"Skin.TimerStart({lost})"]
    assert not holds(timers[lost].findtext("stop"), *true, group) and holds(timers[lost].findtext("stop"), *true) and timers[lost].find("start") is None
    return told


def test_kodi_takes_the_focus_from_an_empty_grid_and_the_skin_remembers_it(skin_built):
    """In the picture in which the last card goes Kodi gives the focus to the first control of the window."""
    timers = built_timers(skin_built)
    assert holds(timers["lm_library_grid"].findtext("start"), LIBRARY, "Control.HasFocus(50)")
    assert taken_from(timers, "lm_library_grid", "lm_library_lost", "ControlGroup(310).HasFocus", LIBRARY)
    assert not taken_from(timers, "lm_library_grid", "lm_library_lost", "ControlGroup(310).HasFocus", LIBRARY, filled(50)), "the viewer went to the head"


@pytest.mark.parametrize("row", [101, 102, 103, 104, 105, 106])
def test_kodi_takes_the_focus_from_a_row_that_goes_and_the_skin_remembers_it(skin_built, row):
    lost = built_timers(skin_built)["lm_home_lost"]
    there = {101: (NO_ALBUMS,), 104: (CONTINUE_EMPTY,), 105: (*EMPTY, filled(105), RADIO)}.get(row, (*EMPTY, filled(row)))
    assert holds(lost.findtext("start"), HOME, NOWHERE, left_on(row), *EMPTY)
    assert not holds(lost.findtext("start"), HOME, left_on(row), *EMPTY), "Kodi gave the focus to another row"
    assert not holds(lost.findtext("start"), HOME, NOWHERE, left_on(row), *there), "the pointer stands between two cards"
    assert not holds(lost.findtext("start"), HOME, NOWHERE, left_on(row), *EMPTY, NOT_LISTED), "Home has just opened"
    assert not holds(lost.findtext("stop"), HOME, NOWHERE, left_on(row), *there) and holds(lost.findtext("stop"), HOME, left_on(row), *EMPTY), "until something has the focus"


@pytest.mark.parametrize("true, place", [
    pytest.param([*EMPTY, "Control.IsVisible(140)"], "141", id="everything has gone"),
    pytest.param([*EMPTY], None, id="the button is not there yet"),
    pytest.param([NO_ALBUMS, ALBUMS_KNOWN], "101,0,absolute", id="films to continue are left"),
    pytest.param([*EMPTY, filled(106)], "106", id="the shows are left"),
    pytest.param([CONTINUE_EMPTY], "104", id="the albums are left"),
])
def test_the_focus_of_home_goes_from_a_row_that_has_gone_to_what_is_left(skin_built, true, place):
    timer = built_timers(skin_built)["lm_home_focus"]
    known = [HOME, NOWHERE, *true]
    assert not holds(timer.findtext("start"), *known), "the pointer stands between two cards"
    assert not holds(timer.findtext("start"), HOME, CHIPS, LOST_ROW, *true), "the viewer went to the chips"
    known.append(LOST_ROW)
    moves = holds(timer.findtext("start"), *known)
    assert moves == (place is not None) and holds(timer.findtext("stop"), *known) != moves
    assert holds(pending_condition(source_timers()["lm_home_focus"]), *known)
    if moves:
        assert goes_to(skin_built, "Home", timer.findtext("onstart"), *known) == place


@pytest.mark.parametrize("true, place", [
    pytest.param([*EMPTY], None, id="still empty"),
    pytest.param([*EMPTY, loading(102), loading(103)], None, id="Kodi looks again"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103)], "103", id="films have come"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103), loading(105)], "103", id="without radio Kodi never looks for the stations"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103), loading(105), "PVR.HasRadioChannels"], None, id="the stations still come"),
    pytest.param([CONTINUE_EMPTY, NO_ALBUMS, filled(103), loading(102), *rows("", "movies", "music", "radio", "shows")], "103", id="nor for a hidden library"),
])
def test_the_focus_leaves_the_button_with_it(skin_built, true, place):
    timer = built_timers(skin_built)["lm_home_focus"]
    moves = holds(timer.findtext("start"), HOME, "Control.HasFocus(141)", *true)
    assert moves == (place is not None) and holds(timer.findtext("stop"), HOME, "Control.HasFocus(141)", *true) != moves
    if moves:
        assert goes_to(skin_built, "Home", timer.findtext("onstart"), *true) == place


def test_a_row_of_buttons_has_its_own_ways_to_the_sides(skin_built):
    """Kodi takes Left and Right of what stands in a horizontal list from the list, and what the button says of them counts for nothing."""
    wrong = []
    for file in sorted((skin_built / "xml").glob("*.xml")):
        for row in ET.parse(file).getroot().iter("control"):
            if row.get("type") == "grouplist" and row.findtext("orientation") == "horizontal":
                named = {(way, one.text) for child in row if child.tag in ("control", "include") for way in ("onleft", "onright") for one in child.findall(way) if (one.text or "").isdigit()}
                own = {(way, one.text) for way in ("onleft", "onright") for one in row.findall(way)}
                wrong += [(file.name, row.get("id"), *way) for way in named - own if way[1] in ("9000", "9001")]
    assert wrong == []
