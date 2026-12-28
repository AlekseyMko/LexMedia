"""The first load after a scan of music is answered at once and without the interface of Kodi: same_list says why."""
import importlib
import sys
from types import ModuleType, SimpleNamespace

import pytest
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_queue_edits import LIB

ALBUMS, ARTISTS, TRACKS = (("plugin://script.lexmedia/albums", "?group=albums&title=All"), ("plugin://script.lexmedia/albums", "?group=artists"),
                           ("plugin://script.lexmedia/tagtracks", "?group=tracks"))
FILMS, TURN = ("plugin://script.lexmedia/folders", "?library=movies"), ("plugin://script.lexmedia/turn", "?before=2")


@pytest.fixture
def lists(monkeypatch, tmp_path):
    """`asks(list)` is Kodi that wants a list: what it is given. `locked`: Kodi holds the lock of its interface, and whoever needs it does not come back in time."""
    state = SimpleNamespace(told=[], made=0, locked=False, asked=[], scans=False, meanwhile=lambda: None)

    def page(options):
        assert not state.locked, "the interface was asked"
        state.made += 1
        state.meanwhile()
        return [("path", f"row {state.made}", True)]

    def turned(options):
        return None

    package = ModuleType("again_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    pages = {"music": {"albums": page, "tagtracks": page, "turn": turned}, "library": {"folders": page}}
    for area in ("edit", "home", "library", "livetv", "music", "player", "settings", "shared"):
        monkeypatch.setitem(sys.modules, f"{package.__name__}.area_{area}", SimpleNamespace(PAGES=pages.get(area, {}), COMMANDS={}))

    def condition(asked):
        assert not state.locked and asked == "Library.IsScanningMusic"
        return state.scans

    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(executebuiltin=state.asked.append, getCondVisibility=condition))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda path: str(tmp_path)))
    note = lambda what: lambda handle, *said, **how: state.told.append((what, *said, *how.items()))
    monkeypatch.setitem(sys.modules, "xbmcplugin", SimpleNamespace(setPluginCategory=note("name"), addDirectoryItems=note("rows"), endOfDirectory=note("end")))
    main = importlib.import_module(f"{package.__name__}.main")
    state.same_list = main.same_list

    def asks(wanted, locked=False):
        state.told, state.locked = [], locked
        state.asked.clear()
        main.directory(wanted[0], 1, wanted[1])
        return [row[1] for said in state.told if said[0] == "rows" for row in said[1]]

    state.asks = asks
    yield state
    for name in [name for name in sys.modules if name.startswith("again_fixture.")]:
        sys.modules.pop(name)


def test_the_two_loads_after_a_scan_have_the_rows_of_before_and_then_the_new_ones(lists):
    assert lists.asks(ALBUMS) == ["row 1"]
    before = lists.told
    lists.same_list.scan_asked()
    assert lists.asks(ALBUMS, locked=True) == ["row 1"] and lists.told == before, "with its name, and Kodi may not keep it"
    assert lists.asked == ["Container.Refresh"], "should the second load not come"
    assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked
    assert lists.asks(ALBUMS) == ["row 3"] and not lists.asked, "and the one that was asked for"


def test_it_is_so_after_every_scan(lists):
    lists.asks(ALBUMS)
    for number in (1, 2, 3):
        lists.same_list.scan_asked()
        lists.same_list.scan_begun()
        assert lists.asks(ALBUMS, locked=True) == [f"row {number}"] and lists.asks(ALBUMS) == [f"row {number + 1}"]


def test_a_scan_told_of_late_does_not_begin_anew(lists):
    """A short scan is over, and its first load answered, before the service has heard of its start."""
    lists.asks(ALBUMS)
    lists.same_list.scan_asked()
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    assert lists.asks(ALBUMS) == ["row 2"]


def test_without_a_scan_every_load_is_a_new_one(lists):
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"]
    lists.same_list.scan_begun()
    lists.same_list.scan_forgotten()
    assert lists.asks(ALBUMS) == ["row 3"] and not lists.asked


@pytest.mark.parametrize("other", [ARTISTS, TRACKS])
def test_another_list_opened_during_a_scan_has_its_own_rows(lists, other):
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans = True
    assert lists.asks(other) == ["row 2"]
    lists.scans = False
    assert lists.asks(other, locked=True) == ["row 2"] and lists.asks(other) == ["row 3"]
    assert lists.asks(ALBUMS) == ["row 4"]


def test_a_list_opened_twice_during_a_scan_is_ready_for_its_end(lists):
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans = True
    assert lists.asks(ALBUMS) == ["row 1"] and lists.asks(ALBUMS) == ["row 2"]
    lists.scans = False
    assert lists.asks(ALBUMS, locked=True) == ["row 2"] and lists.asks(ALBUMS) == ["row 3"]


@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("ends", [True, False])
def test_a_scan_that_ends_while_a_list_is_made(lists, ends, known):
    """Kodi loads the list it shows twice more within that load, and all take the same rows from one object. What was read during the scan is old besides.
    `known`: the scan still ran when the list was asked for; else it was over by then, but Kodi had not come to load its list for it."""
    lists.same_list.scan_begun()
    lists.scans, lists.meanwhile = known or not ends, lambda: setattr(lists, "scans", not ends)
    assert lists.asks(ALBUMS) == ([] if ends else ["row 1"])
    assert lists.asked == (["NotifyAll(script.lexmedia,music_load_anew)"] if ends else []), "Kodi drops a Container.Refresh during a load, so the service asks once it is over"
    lists.meanwhile = lambda: None
    if ends:
        lists.same_list.scan_forgotten()
        assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked


@pytest.mark.parametrize("ends", ["before", "after"])
def test_the_list_that_was_open_is_not_given_again_within_the_load_of_another(lists, ends):
    """Kodi shows the old list until the new one is there, and loads the old one at the end of the scan: the new list would be given its rows."""
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans, given = ends == "after", []

    def meanwhile():
        lists.scans, lists.meanwhile = False, lambda: None
        given.append(lists.asks(ALBUMS))

    lists.meanwhile = meanwhile
    assert lists.asks(ARTISTS) == [] and given == [[]] and lists.asked[-1] == "NotifyAll(script.lexmedia,music_load_anew)"


def test_a_scan_that_ends_while_the_tiles_of_films_are_made_is_nothing_to_them(lists):
    lists.same_list.scan_begun()
    lists.scans, lists.meanwhile = True, lambda: setattr(lists, "scans", False)
    assert lists.asks(FILMS) == ["row 1"] and not lists.asked


def test_the_tiles_of_films_are_always_new(lists):
    """They fill a list that Kodi does not load twice."""
    lists.asks(FILMS)
    lists.same_list.scan_begun()
    assert lists.asks(FILMS) == ["row 2"]


def test_a_list_turned_to_another_page_is_a_new_one(lists):
    """Kodi asks for the list again after the row that turns it, and the page is another one then."""
    lists.asks(TRACKS)
    lists.same_list.scan_begun()
    lists.scans = True
    assert lists.asks(TURN) == [] and lists.told == [("end", ("succeeded", False))]
    assert lists.asks(TRACKS) == ["row 2"]


def test_the_end_of_a_scan_can_be_told_twice(lists):
    lists.same_list.scan_forgotten()
    lists.same_list.scan_begun()
    lists.same_list.scan_begun()
    lists.same_list.scan_forgotten()
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"]


def test_the_service_says_when_a_scan_runs(home, monkeypatch):  # noqa: F811
    listener, said = home.listener, []
    same_list = sys.modules[f"{home.area.__package__}.area_music"].same_list
    monkeypatch.setattr(same_list, "scan_begun", lambda: said.append(True))
    monkeypatch.setattr(same_list, "scan_forgotten", lambda: said.append(False))
    listener.onScanStarted("video")
    assert said == []
    listener.onScanStarted("music")
    assert said == [True]
    home.skin = "skin.estuary"
    listener.onScanFinished("music")
    assert said == [True, False], "nobody else tells of the end there"
