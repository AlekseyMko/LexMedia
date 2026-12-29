"""The first titles of a library come to the lists that were empty: Kodi asks again only for a list with items. A list with titles is left to Kodi."""
import re
import xml.etree.ElementTree as ET
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from builder.areas.library import FILLED_LISTS
from fake_kodi_library import FakeKodi
from test_helper_python_3_8 import Properties
from test_home_focus_after_menu import filled, holds, loading, rows
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_next_episode import window
from test_ready_signal import built_timers

HOME, LIBRARY = "Window.IsActive(home)", "Window.IsActive(1140)"
FILMS, SHOWS = "String.IsEmpty(Skin.String(library))", "String.IsEqual(Skin.String(library),shows)"
HOME_ROWS = {row: str(row) for row in range(102, 110)}  # a row of Home has a mark of its own for all its libraries
ROWS = {row: HOME_ROWS[row] for row in (102, 103, 106)}  # the posters, as they stand while nothing is stored
LISTS = dict.fromkeys(FILLED_LISTS, "any")  # those of a library ask when any library holds other titles, so one table does for all of them


@pytest.fixture
def held(home, monkeypatch):  # noqa: F811
    """What the helper tells the skin about a library with these films (the names of their tags) and shows. own1 has those with the tag Kids."""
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
    monkeypatch.setattr(home.area.library_list, "now", lambda: (state.list, {}))
    monkeypatch.setattr(home.area.xbmc, "getInfoLabel", lambda name: state.strings.get(name, ""))
    state.list, state.strings = home.area.libraries.add("movies", "tags", ["Kids"], home.area.libraries.sound({})), {}

    def told(what="scanned", names=("movies", "own1", "shows")):
        home.area.refresh(what)
        return {name: props.get(f"lm.held.{name}", "") for name in names}

    state.told, state.any, state.libraries = told, lambda: props.get("lm.held.any", ""), home.area.libraries
    return state


def test_an_empty_library_holds_nothing(held):
    assert held.told() == {"movies": "", "own1": "", "shows": ""}


@pytest.mark.parametrize("what", ["scanned", "", "list"])
def test_a_library_tells_its_first_titles_each_kind_for_itself(held, what):
    held.told()
    held.films = [["Drama"], ["Drama"]]
    first = held.told(what)
    assert first["movies"] and not first["own1"] and not first["shows"]
    held.films, held.shows = [["Drama"], ["Drama"], ["Kids"]], 1
    second = held.told(what)
    assert second["movies"] == first["movies"], "the same films are not told twice"
    assert second["own1"] and second["shows"]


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
    for held.films, held.shows in (([["Drama"]], 0), ([["Drama"]], 1), ([["Drama"], ["Kids"]], 1), ([["Drama"], ["Kids"]], 2), ([], 2), ([["Drama"], ["Kids"]], 2)):
        held.told()
        marks.append(held.any())
        held.told()
        assert held.any() == marks[-1], "the same titles are not told twice"
    assert len({*marks}) == len(marks) and all(marks)
    held.films, held.shows = [], 0
    held.told()
    assert held.any() == ""


def test_an_own_library_and_every_row_of_home_tell_their_titles_too(held):
    both = held.libraries.add("movies", "tags", ["Fun"], held.list)
    held.list, held.films, held.shows = both, [["Kids"], ["Fun"], ["Fun"]], 1
    held.strings = {"Skin.String(home_place_1)": "movies_own1_own2", "Skin.String(home_place_2)": "none"}
    names = ("movies", "own2", "own1", "shows", "own3", *range(102, 110))
    said = held.told(names=names)
    assert not said["movies"] and [said[name].partition("-")[0] for name in ("own2", "own1", "shows")] == ["2", "1", "1"]
    assert said[102] == said["own1"] + said["own2"] and said[105] == said["shows"] and not any(said[row] for row in (103, 104, 106, 107, 108, 109))
    held.list = held.libraries.set_hidden("own1", both, True)
    assert held.told(names=names)[102] == said["own2"], "the row shows no hidden library"
    held.list = held.libraries.delete("own1", both)
    after = held.told(names=names)
    assert not after["own1"] and after["movies"] and after[102] == after["movies"] + said["own2"]


@pytest.mark.parametrize("first", ["count_titles", "tell_titles"])
def test_many_quick_changes_of_the_list_are_counted_twice_at_most_and_the_last_one_counts(home, held, monkeypatch, first):  # noqa: F811
    """Each change asks from a thread of its own while Kodi still counts for the first one, or for a scan."""
    kids = held.libraries.add("movies", "tags", ["Kids"], held.libraries.sound({}))
    held.list, held.films = kids, [["Kids"], ["Drama"]]
    begun, on, counts, call = Event(), Event(), [], home.area.kodi.call

    def slow(method, params):
        counts.append(method)
        begun.set()
        on.wait(5)
        return call(method, params)
    monkeypatch.setattr(home.area.kodi, "call", slow)
    calls = [Thread(target=getattr(home.area, name)) for name in (first, *["count_titles"] * 5)]
    calls[0].start()
    begun.wait(5)
    held.list = held.libraries.set_values("own1", kids, ["Drama", "Kids"])
    for one in calls[1:]:
        one.start()
    on.set()
    for one in calls:
        one.join()
    assert home.area.kodi.home().get("lm.held.own1", "").startswith("2-") and not home.area.kodi.home().get("lm.held.movies")
    assert len(counts) == 2 * 3, "Movies, TV shows and the own one"
    home.area.tell_titles()
    assert len(counts) == 3 * 3, "a scan is always counted"


def asked(skin_built, name, *true):
    """The lists that the timer asks Kodi for anew."""
    timer = built_timers(skin_built)[name]
    if not holds(timer.findtext("start"), *true):
        return set()
    return {int(list_[1]) for way in timer.findall("onstart") if (list_ := re.match(r"SetProperty\(lm\.asked\.(\d+),", way.text)) and holds(way.get("condition"), *true)}


def nothing_held(library):
    return f"String.IsEmpty(Window(home).Property(lm.held.{library}))"


def told_before(ident, library):
    return f"String.IsEqual(Window(home).Property(lm.asked.{ident}),Window(home).Property(lm.held.{library}))"


@pytest.mark.parametrize("timer, window, lists", [("lm_home_fill", HOME, HOME_ROWS), ("lm_library_fill", LIBRARY, LISTS)])
def test_only_an_empty_list_of_a_library_with_titles_is_asked_for_and_only_once(skin_built, timer, window, lists):
    nothing = [nothing_held(library) for library in lists.values()]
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
    found = window(skin_built, name, lambda condition: "Skin.String(row_" not in condition or holds(condition))
    for ident, library in lists.items():
        group = found.find(f".//control[@id='{ident + 5000}']")
        path, visible = group.findtext(f"control[@id='{ident}']/content"), group.findtext("visible")
        assert path.endswith(f"$INFO[Window(home).Property(lm.asked.{ident}),&asked=,]")
        assert holds(visible, "true"), "titles wait for it"
        assert not holds(visible, "true", nothing_held(library))
        assert not holds(visible, "true", told_before(ident, library))


def test_every_address_of_the_lists_can_take_one_more_option(skin_built):
    library, *rows = ([value.text for value in ET.parse(skin_built / f"xml/Includes_LexMedia_{area}.xml").findall(f"variable[@name='{name}']/value")]
                      for area, name in (("Library", "LM_LibraryPath"), *(("Home", f"LM_RowPath_{row}") for row in HOME_ROWS)))
    assert len(library) > 4 and [len(row) for row in rows] == [4] * len(HOME_ROWS)
    assert all("/?" in address or address.startswith("plugin://script.lexmedia/folders?library=") for address in sum(rows, library))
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
    assert row_timer(105, stations, (*stations, "PVR.HasRadioChannels", *rows("movies", "movies", "music", "", "shows"))) == [False, False]
