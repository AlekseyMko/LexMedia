"""The first titles of a library come to the lists that were empty: Kodi asks again only for a list with items. A list with titles is left to Kodi."""
import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from builder.areas.library import FILLED_LISTS
from fake_kodi_library import FakeKodi
from test_helper_python_3_8 import Properties
from test_home_focus_after_menu import filled, holds, loading
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_next_episode import window
from test_ready_signal import built_timers

HOME, LIBRARY = "Window.IsActive(home)", "Window.IsActive(1140)"
FILMS, SHOWS = "String.IsEmpty(Skin.String(library))", "String.IsEqual(Skin.String(library),shows)"
ROWS = {102: "cartoons", 103: "movies", 106: "shows"}
LISTS = dict.fromkeys(FILLED_LISTS, "any")  # those of a library ask when any library holds other titles, so one table does for all of them


@pytest.fixture
def held(home, monkeypatch):  # noqa: F811
    """What the helper tells the skin about a library with these films (the names of their tags) and shows."""
    props, state = Properties(), SimpleNamespace(films=[], shows=0, clock=0.0)

    def call(method, params):
        films = [{"movieid": number, "tag": tags} for number, tags in enumerate(state.films)]
        return FakeKodi(films, [{"tvshowid": number} for number in range(state.shows)]).call(method, {**params, "properties": []})

    def clock():
        state.clock += 1
        return state.clock

    monkeypatch.setattr(home.area.kodi, "home", lambda: props)
    monkeypatch.setattr(home.area.kodi, "call", call)
    monkeypatch.setattr(home.area.time, "time", clock)

    def told(what="scanned"):
        home.area.refresh(what)
        return {name: props.get(f"lm.held.{name}", "") for name in ("movies", "cartoons", "shows")}

    state.told, state.any = told, lambda: props.get("lm.held.any", "")
    return state


def test_an_empty_library_holds_nothing(held):
    assert held.told() == {"movies": "", "cartoons": "", "shows": ""}


@pytest.mark.parametrize("what", ["scanned", "", "list"])
def test_a_library_tells_its_first_titles_each_kind_for_itself(held, what):
    held.told()
    held.films = [["Drama"], ["Drama"]]
    first = held.told(what)
    assert first["movies"] and not first["cartoons"] and not first["shows"]
    held.films, held.shows = [["Drama"], ["Drama"], ["Cartoons"]], 1
    second = held.told(what)
    assert second["movies"] == first["movies"], "the same films are not told twice"
    assert second["cartoons"] and second["shows"]


def test_the_same_number_of_titles_after_an_empty_library_is_told_again(held):
    held.films = [["Drama"]]
    first = held.told()["movies"]
    held.films = []
    assert not held.told()["movies"]
    held.films = [["Drama"]]
    assert held.told()["movies"] not in ("", first)


def test_one_mark_changes_with_the_titles_of_any_library(held):
    held.told()
    assert held.any() == ""
    marks = []
    for held.films, held.shows in (([["Drama"]], 0), ([["Drama"]], 1), ([["Drama"], ["Cartoons"]], 1), ([["Drama"], ["Cartoons"]], 2), ([], 2), ([["Drama"], ["Cartoons"]], 2)):
        held.told()
        marks.append(held.any())
        held.told()
        assert held.any() == marks[-1], "the same titles are not told twice"
    assert len({*marks}) == len(marks) and all(marks)
    held.films, held.shows = [], 0
    held.told()
    assert held.any() == ""


def asked(skin_built, name, *true):
    """The lists that the timer asks Kodi for anew."""
    timer = built_timers(skin_built)[name]
    if not holds(timer.findtext("start"), *true):
        return set()
    return {int(list_[1]) for way in timer.findall("onstart") if (list_ := re.match(r"SetProperty\(lm\.asked\.(\d+),", way.text)) and holds(way.get("condition"), *true)}


def nothing_held(library):
    return f"String.IsEmpty(Window(home).Property(lm.held.{library}))"


def told_before(ident, library):
    """A row of Home, which can hold two libraries, asks with the marks of all."""
    return f"String.{'Contains' if ident in ROWS else 'IsEqual'}(Window(home).Property(lm.asked.{ident}),Window(home).Property(lm.held.{library}))"


@pytest.mark.parametrize("timer, window, lists", [("lm_home_fill", HOME, ROWS), ("lm_library_fill", LIBRARY, LISTS)])
def test_only_an_empty_list_of_a_library_with_titles_is_asked_for_and_only_once(skin_built, timer, window, lists):
    nothing = [nothing_held(library) for library in ("movies", "cartoons", "shows", "any")]
    assert asked(skin_built, timer, window, FILMS) == set(lists)
    assert asked(skin_built, timer, window, FILMS, *nothing) == set()
    assert asked(skin_built, timer, FILMS) == set(), "another window"
    assert asked(skin_built, timer, window, FILMS, "System.HasActiveModalDialog") == set(), "Kodi would look for the list in the dialog"
    for ident, library in lists.items():
        assert asked(skin_built, timer, window, FILMS, filled(ident)) == set(lists) - {ident}
        assert asked(skin_built, timer, window, FILMS, loading(ident)) == set(lists) - {ident}
        assert asked(skin_built, timer, window, FILMS, told_before(ident, library)) == set(lists) - {ident}


def test_the_timer_names_every_list_of_the_table_with_the_mark_of_all(skin_built):
    """The timer of the library is written by hand, so a list that is only added to the table would never fill."""
    said = [way.text for way in built_timers(skin_built)["lm_library_fill"].findall("onstart")]
    assert said == [f"SetProperty(lm.asked.{row},$INFO[Window(home).Property(lm.held.any)],home)" for row in FILLED_LISTS]


@pytest.mark.parametrize("library", [FILMS, SHOWS, "String.IsEqual(Skin.String(library),own8)"])
def test_the_lists_ask_whatever_library_is_on_the_screen(skin_built, library):
    assert asked(skin_built, "lm_library_fill", LIBRARY, library) == {*LISTS}


@pytest.mark.parametrize("name, lists", [("Home.xml", ROWS), ("Custom_1140_LexMediaLibrary.xml", {number: name for number, name in LISTS.items() if number != 50})])
def test_a_row_that_is_asked_for_has_another_address_and_is_there_to_take_the_answer(skin_built, name, lists):
    """Kodi never fills a list in a hidden group."""
    found = window(skin_built, name, lambda condition: "home_place" not in condition or holds(condition))
    for ident, library in lists.items():
        group = found.find(f".//control[@id='{ident + 5000}']")
        path, visible = group.findtext(f"control[@id='{ident}']/content"), group.findtext("visible")
        assert path.endswith(f"$INFO[Window(home).Property(lm.asked.{ident}),&asked=,]")
        assert holds(visible, "true"), "titles wait for it"
        assert not holds(visible, "true", nothing_held(library))
        assert not holds(visible, "true", told_before(ident, library))


def test_every_address_of_the_lists_can_take_one_more_option(skin_built):
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()
    addresses = [value.text for name in ("LM_LibraryPath", "LM_MoviePath_movies", "LM_MoviePath_cartoons", "LM_MoviePath_shows")
                 for value in root.findall(f"variable[@name='{name}']/value")]
    assert len(addresses) > 8 and all("/?" in address or address.startswith("plugin://script.lexmedia/folders?library=") for address in addresses)
    grid = next(one for one in ET.parse(skin_built / "xml/Custom_1140_LexMediaLibrary.xml").iter("control") if one.get("id") == "50")
    assert grid.findtext("content") == "$VAR[LM_LibraryPath]$INFO[Window(home).Property(lm.asked.50),&asked=,]"


ROW_THERE = {101: (), **{row: (filled(row),) for row in ROWS}, 104: (), 105: (filled(105), "PVR.HasRadioChannels")}
ROW_GONE = {101: ("String.IsEmpty(Window(home).Property(lm.continue))",), 104: ("String.IsEmpty(Window(home).Property(lm.albums))",)}
IN_THE_ROWS, DIALOG = "ControlGroup(5000).HasFocus", "System.HasActiveModalDialog"


@pytest.fixture
def row_timer(skin_built):
    """The timer of a row, as Kodi runs it: every look at these facts, one after the other. Told is whether a look gives the focus again."""
    def follow(row, *looks):
        timer, runs, told = built_timers(skin_built)[f"lm_home_came_{row}"], False, []
        for look in looks:
            starts = not runs and holds(timer.findtext("start"), *look)
            told.append([way.text for way in timer.findall("onstart") if holds(way.get("condition"), *look)] == ["SetFocus($INFO[System.CurrentControlID])"] if starts else False)
            runs = starts or runs and not holds(timer.findtext("stop"), *look)
        return told

    return follow


@pytest.mark.parametrize("row", ROW_THERE)
def test_a_row_that_has_come_brings_the_row_with_the_focus_back_into_view_once(row_timer, row):
    here = (HOME, IN_THE_ROWS)
    gone, there = (*here, *ROW_GONE.get(row, ())), (*here, *ROW_THERE[row])
    assert row_timer(row, gone, there, there) == [False, True, False]
    assert row_timer(row, there, gone, there) == [True, False, True], "it went and came again"
    assert row_timer(row, there, ROW_THERE[row], ROW_GONE.get(row, ()), there) == [True, False, False, False], "another window came over Home"
    assert row_timer(row, gone, (*there, DIALOG), there) == [False, False, True], "Kodi would look for the row in the dialog"


def test_a_row_that_comes_takes_no_focus_from_elsewhere(row_timer):
    assert row_timer(105, (HOME, *ROW_THERE[105])) == [False], "the focus is in the side menu"
    assert row_timer(105, (HOME, IN_THE_ROWS, "Control.HasFocus(141)", *ROW_THERE[105])) == [False], "it goes from the button of an empty Home to the titles"


def test_a_row_without_a_library_never_comes(row_timer):
    stations = (HOME, IN_THE_ROWS, ROW_THERE[105][0])
    assert row_timer(105, stations, (*stations, "PVR.HasRadioChannels", "Skin.HasSetting(hide_radio)")) == [False, False]
