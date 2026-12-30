"""The first load after a scan of music is answered at once and without the interface of Kodi: same_list says why."""
import importlib
import sys
from types import ModuleType, SimpleNamespace

import pytest
from test_helper_python_3_8 import Properties
from test_home_refresh import home, music_area  # noqa: F401
from test_kodi_skin_queue_edits import LIB

ALBUMS, ARTISTS, TRACKS = (("plugin://script.lexmedia/albums", "?group=albums&title=All"), ("plugin://script.lexmedia/albums", "?group=artists"),
                           ("plugin://script.lexmedia/tagtracks", "?group=tracks"))
ANEW = "NotifyAll(script.lexmedia,music_load_anew)"
FILMS, TURN = ("plugin://script.lexmedia/folders", "?library=movies"), ("plugin://script.lexmedia/turn", "?before=2")


@pytest.fixture
def lists(monkeypatch, tmp_path):
    """`asks(list)` is Kodi that wants a list: what it is given. `locked`: Kodi holds the lock of its interface, and whoever needs it does not come back in time."""
    state = SimpleNamespace(told=[], made=0, locked=False, asked=[], scans=False, meanwhile=lambda: None, turned=False, given_up=False)

    def page(options):
        assert not state.locked, "the interface was asked"
        state.made += 1
        state.meanwhile()
        return [("path", f"row {state.made}", True)]

    def turned(options):
        state.turned = True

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
    class Home(Properties):
        def getProperty(self, name):
            assert not state.locked, "the interface was asked"
            return super().getProperty(name)

    window = Home()
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda _: window))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda path: str(tmp_path)))
    note = lambda what: lambda handle, *said, **how: state.told.append((what, *said, *how.items())) or not state.given_up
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


def test_during_a_scan_and_after_it_the_open_list_has_the_rows_of_before(lists):
    assert lists.asks(ALBUMS) == ["row 1"]
    before = lists.told
    lists.same_list.scan_begun()
    for _ in range(3):
        assert lists.asks(ALBUMS, locked=True) == ["row 1"] and lists.told == before, "with its name, and Kodi may not keep it"
        assert lists.asked == [ANEW]
    lists.same_list.scan_forgotten()
    assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked


def test_the_service_can_have_it_made_anew_during_the_scan(lists):
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans = True
    assert lists.asks(ALBUMS) == ["row 1"]
    lists.same_list.tell(lists.same_list.FRESH)
    assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked
    assert lists.asks(ALBUMS, locked=True) == ["row 2"] and lists.asked == [ANEW], "and is ready for the end"


def test_without_a_scan_every_load_is_a_new_one(lists):
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked


@pytest.mark.parametrize("other", [ARTISTS, TRACKS])
def test_another_list_opened_during_a_scan_has_its_own_rows(lists, other):
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans = True
    assert lists.asks(other) == ["row 2"] and not lists.asked
    lists.scans = False
    assert lists.asks(other, locked=True) == ["row 2"]


@pytest.mark.parametrize("ends", [True, False])
def test_a_scan_that_ends_while_a_list_is_made(lists, ends):
    """Kodi loads the list it shows twice more within that load, and all take the same rows from one object. What was read during the scan is old besides."""
    lists.same_list.scan_begun()
    lists.scans, lists.meanwhile = True, lambda: setattr(lists, "scans", not ends)
    assert lists.asks(ALBUMS) == ([] if ends else ["row 1"]) and lists.asked == ([ANEW] if ends else [])
    lists.meanwhile = lambda: None
    lists.same_list.scan_forgotten()
    assert lists.asks(ALBUMS) == ["row 2"]


def test_a_list_asked_for_after_the_end_is_not_read_at_all(lists):
    """Kodi may not have heard of the end yet. Nobody would get the rows, and reading them takes a TV box seconds, while the load that counts waits for the same database."""
    lists.same_list.scan_begun()
    assert lists.asks(ALBUMS) == [] and not lists.made and lists.asked == [ANEW]
    assert lists.asks(TURN) == [] and lists.told == [("rows", [], 0), ("end", ("succeeded", False))] and lists.turned, "but the press on Load more counts"


def test_a_list_that_was_not_read_always_asks(lists):
    """The service can put the file away between the first look at it and the last."""
    lists.same_list.scan_begun()
    looks = [True, False]
    lists.same_list.over = lambda: looks.pop(0)
    assert lists.asks(ALBUMS) == [] and lists.asked == [ANEW]


def test_the_list_that_was_open_is_not_given_again_within_the_load_of_another(lists):
    """Kodi shows the old list until the new one is there, and loads the old one at the end of the scan: the new list would be given its rows."""
    lists.asks(ALBUMS)
    lists.same_list.scan_begun()
    lists.scans, given = True, []

    def meanwhile():
        lists.scans, lists.meanwhile = False, lambda: None
        given.append(lists.asks(ALBUMS))

    lists.meanwhile = meanwhile
    assert lists.asks(ARTISTS) == [] and given == [[]] and lists.asked[-1] == ANEW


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
    assert lists.asks(TURN) == [] and lists.told == [("rows", [], 0), ("end", ("succeeded", False))]
    assert lists.asks(TRACKS) == ["row 2"]


def test_the_end_of_a_scan_can_be_told_twice(lists):
    lists.same_list.scan_forgotten()
    lists.same_list.scan_begun()
    lists.same_list.scan_begun()
    lists.same_list.scan_forgotten()
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"]


@pytest.mark.parametrize("wanted", [ALBUMS, FILMS, TURN])
def test_a_list_that_kodi_has_given_up_ends_the_script_and_says_no_end(lists, wanted):
    """Back during the load. Kodi would stop a script that says the end of its list while it is ending, and crash over it, see main.end."""
    lists.given_up = True
    with pytest.raises(SystemExit):
        lists.asks(wanted)
    assert [said[0] for said in lists.told if said[0] != "name"] == ["rows"] and not lists.asked


def test_a_list_given_up_at_the_end_of_a_scan_still_has_the_open_one_loaded_anew(lists):
    lists.same_list.scan_begun()
    lists.given_up = True
    with pytest.raises(SystemExit):
        lists.asks(ALBUMS)
    assert lists.asked == [ANEW]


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
