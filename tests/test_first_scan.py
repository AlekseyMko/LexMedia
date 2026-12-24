"""The first titles of a library come to the lists that were empty: Kodi asks again only for a list with items. A list with titles is left to Kodi."""
import re
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from fake_kodi_library import FakeKodi
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_next_episode import window
from test_listening_bar_skin import holds
from test_ready_signal import built_timers

HOME, LIBRARY = "Window.IsActive(home)", "Window.IsActive(1140)"
FILMS, SHOWS = "String.IsEmpty(Skin.String(library))", "String.IsEqual(Skin.String(library),shows)"
ROWS = {102: "cartoons", 103: "movies", 106: "shows"}
LISTS = {50: "movies", 121: "movies", 122: "movies", 123: "cartoons", 124: "cartoons", 125: "shows", 126: "shows"}


@pytest.fixture
def held(home, monkeypatch):  # noqa: F811
    """What the helper tells the skin about a library with these films (the names of their tags) and shows."""
    props, state = {}, SimpleNamespace(films=[], shows=0, clock=0.0)
    window = SimpleNamespace(getProperty=lambda name: props.get(name, ""), setProperty=props.__setitem__, clearProperty=lambda name: props.pop(name, None))

    def call(method, params):
        films = [{"movieid": number, "tag": tags} for number, tags in enumerate(state.films)]
        return FakeKodi(films, [{"tvshowid": number} for number in range(state.shows)]).call(method, {**params, "properties": []})

    def clock():
        state.clock += 1
        return state.clock

    monkeypatch.setattr(home.area.kodi, "home", lambda: window)
    monkeypatch.setattr(home.area.kodi, "call", call)
    monkeypatch.setattr(home.area.time, "time", clock)

    def told(what="scanned"):
        home.area.refresh(what)
        return {name: props.get(f"lm.held.{name}", "") for name in ("movies", "cartoons", "shows")}

    state.told = told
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


def asked(skin_built, name, *true):
    """The lists that the timer asks Kodi for anew."""
    timer = built_timers(skin_built)[name]
    if not holds(timer.findtext("start"), *true):
        return set()
    return {int(re.match(r"SetProperty\(lm\.asked\.(\d+),", way.text)[1]) for way in timer.findall("onstart") if holds(way.get("condition"), *true)}


def nothing_held(library):
    return f"String.IsEmpty(Window(home).Property(lm.held.{library}))"


def told_before(ident, library):
    return f"String.IsEqual(Window(home).Property(lm.asked.{ident}),Window(home).Property(lm.held.{library}))"


@pytest.mark.parametrize("timer, window, lists", [("lm_home_fill", HOME, ROWS), ("lm_library_fill", LIBRARY, LISTS)])
def test_only_an_empty_list_of_a_library_with_titles_is_asked_for_and_only_once(skin_built, timer, window, lists):
    nothing = [nothing_held(library) for library in ("movies", "cartoons", "shows")]
    assert asked(skin_built, timer, window, FILMS) == set(lists)
    assert asked(skin_built, timer, window, FILMS, *nothing) == set()
    assert asked(skin_built, timer, FILMS) == set(), "another window"
    assert asked(skin_built, timer, window, FILMS, "System.HasActiveModalDialog") == set(), "Kodi would look for the list in the dialog"
    for ident, library in lists.items():
        assert asked(skin_built, timer, window, FILMS, f"Integer.IsGreater(Container({ident}).NumItems,0)") == set(lists) - {ident}
        assert asked(skin_built, timer, window, FILMS, f"Container({ident}).IsUpdating") == set(lists) - {ident}
        assert asked(skin_built, timer, window, FILMS, told_before(ident, library)) == set(lists) - {ident}


def test_the_list_of_a_library_follows_the_library_on_the_screen(skin_built):
    others = [f"Integer.IsGreater(Container({ident}).NumItems,0)" for ident in LISTS if ident != 50]
    assert asked(skin_built, "lm_library_fill", LIBRARY, SHOWS, *others, nothing_held("shows")) == set()
    assert asked(skin_built, "lm_library_fill", LIBRARY, SHOWS, *others, nothing_held("movies")) == {50}


@pytest.mark.parametrize("name, lists", [("Home.xml", ROWS), ("Custom_1140_LexMediaLibrary.xml", {number: name for number, name in LISTS.items() if number != 50})])
def test_a_row_that_is_asked_for_has_another_address_and_is_there_to_take_the_answer(skin_built, name, lists):
    """Kodi never fills a list in a hidden group."""
    found = window(skin_built, "xml", name)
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
    assert len(addresses) > 8 and all("/?" in address for address in addresses)
    grid = next(one for one in ET.parse(skin_built / "xml/Custom_1140_LexMediaLibrary.xml").iter("control") if one.get("id") == "50")
    assert grid.findtext("content") == "$VAR[LM_LibraryPath]$INFO[Window(home).Property(lm.asked.50),&asked=,]"
