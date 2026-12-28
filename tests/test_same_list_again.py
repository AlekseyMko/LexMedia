"""At the end of every scan of music Kodi 21 loads the open list twice. If the first load takes more than 100 ms, the second runs within it, and both can take the same
rows from one object, which ends Kodi. It holds the lock of its interface for those 100 ms, so an answer in time asks the interface nothing."""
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
    state = SimpleNamespace(told=[], made=0, locked=False, asked=[])

    def page(options):
        assert not state.locked, "the interface was asked"
        state.made += 1
        return [("path", f"row {state.made}", True)]

    def turned(options):
        return None

    package = ModuleType("again_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    pages = {"music": {"albums": page, "tagtracks": page, "turn": turned}, "library": {"folders": page}}
    for area in ("edit", "home", "library", "livetv", "music", "player", "settings", "shared"):
        monkeypatch.setitem(sys.modules, f"{package.__name__}.area_{area}", SimpleNamespace(PAGES=pages.get(area, {}), COMMANDS={}))
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(executebuiltin=state.asked.append))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda path: str(tmp_path)))
    note = lambda what: lambda handle, *said, **how: state.told.append((what, *said, *how.items()))
    monkeypatch.setitem(sys.modules, "xbmcplugin", SimpleNamespace(setPluginCategory=note("name"), addDirectoryItems=note("rows"), endOfDirectory=note("end")))
    main = importlib.import_module(f"{package.__name__}.main")
    state.same_list = main.same_list

    def asks(wanted, locked=False):
        state.told, state.locked = [], locked
        state.asked.clear()
        main.directory(wanted[0], 1, wanted[1])
        return [said[1][0][1] for said in state.told if said[0] == "rows"]

    state.asks = asks
    yield state
    for name in [name for name in sys.modules if name.startswith("again_fixture.")]:
        sys.modules.pop(name)


def test_the_two_loads_after_a_scan_have_the_rows_of_before_and_then_the_new_ones(lists):
    assert lists.asks(ALBUMS) == ["row 1"]
    before = lists.told
    lists.same_list.scan_runs(True)
    assert lists.asks(ALBUMS, locked=True) == ["row 1"] and lists.told == before, "with its name, and Kodi may not keep it"
    assert lists.asked == ["Container.Refresh"], "should the second load not come"
    assert lists.asks(ALBUMS) == ["row 2"] and not lists.asked


def test_it_is_so_after_every_scan(lists):
    lists.asks(ALBUMS)
    lists.same_list.scan_runs(True)
    for number in (1, 2, 3):
        assert lists.asks(ALBUMS, locked=True) == [f"row {number}"] and lists.asks(ALBUMS) == [f"row {number + 1}"]


def test_without_a_scan_every_load_is_a_new_one(lists):
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"]
    lists.same_list.scan_runs(True)
    lists.same_list.scan_runs(False)
    assert lists.asks(ALBUMS) == ["row 3"] and not lists.asked


@pytest.mark.parametrize("other", [ARTISTS, TRACKS])
def test_another_list_opened_while_a_scan_runs_has_its_own_rows(lists, other):
    lists.asks(ALBUMS)
    lists.same_list.scan_runs(True)
    assert lists.asks(other) == ["row 2"] and lists.asks(other, locked=True) == ["row 2"]
    lists.asks(other)
    assert lists.asks(ALBUMS) == ["row 4"]


def test_the_tiles_of_films_are_always_new(lists):
    """They fill a list that Kodi does not load twice."""
    lists.asks(FILMS)
    lists.same_list.scan_runs(True)
    assert lists.asks(FILMS) == ["row 2"]


def test_a_list_turned_to_another_page_is_a_new_one(lists):
    """Kodi asks for the list again after the row that turns it, and the page is another one then."""
    lists.asks(TRACKS)
    lists.same_list.scan_runs(True)
    assert lists.asks(TURN) == [] and lists.told == [("end", ("succeeded", False))]
    assert lists.asks(TRACKS) == ["row 2"]


def test_the_end_of_a_scan_can_be_told_twice(lists):
    lists.same_list.scan_runs(False)
    lists.same_list.scan_runs(True)
    lists.same_list.scan_runs(True)
    lists.same_list.scan_runs(False)
    lists.asks(ALBUMS)
    assert lists.asks(ALBUMS) == ["row 2"]


def test_the_service_says_when_a_scan_runs(home, monkeypatch):  # noqa: F811
    listener, said = home.listener, []
    monkeypatch.setattr(sys.modules[f"{home.area.__package__}.area_music"].same_list, "scan_runs", said.append)
    listener.onScanStarted("video")
    assert said == []
    listener.onScanStarted("music")
    assert said == [True]
    home.skin = "skin.estuary"
    listener.onScanFinished("music")
    assert said == [True, False], "nobody else tells of the end there"
