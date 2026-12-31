import importlib
import os
import sys
from functools import lru_cache
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from fake_kodi_library import FakeKodi, SCOPE, libraries_are

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin"))


class NeedsTheBuildPython:
    """The helper is also tested on Python 3.8, the one inside Kodi 21 for Windows. A test that reaches the build tools is skipped there."""

    TOOLS = ("builder", "fontTools", "numpy", "repository")

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name in cls.TOOLS:
            pytest.skip("the build tools need Python 3.12", allow_module_level=True)


if sys.version_info < (3, 12):
    sys.meta_path.insert(0, NeedsTheBuildPython)


PROCESSES = 6
IS_WORKER = "PYTEST_XDIST_WORKER" in os.environ


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config):
    """The whole suite runs side by side. Chosen files run in one process, which is faster for a few of them; -n says otherwise."""
    options = config.option
    if IS_WORKER or hasattr(config, "workerinput"):  # a worker comes through here as well, and workers with workers of their own never end
        return
    if options.usepdb or options.trace or options.capture == "no" or options.collectonly:
        return
    if config.args_source is config.ArgsSource.TESTPATHS and getattr(options, "numprocesses", 0) is None:
        options.numprocesses, options.dist = min(PROCESSES, os.cpu_count() or 1), "worksteal"


@lru_cache(maxsize=None)
def code_of(source, path):
    return compile(source, path, "exec", dont_inherit=True)


# most tests import the helper anew, and where Python writes no bytecode each import would compile it again
SourceFileLoader.source_to_code = lambda self, data, path, **_: code_of(bytes(data), str(path))

OF_KODI = ("lexmedia", "xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs")


def of_kodi():
    return {name: module for name, module in sys.modules.items() if name.partition(".")[0] in OF_KODI}


def no_module_left_behind():
    """A module of the helper keeps the stand-ins for Kodi it was imported with, in sys.modules and as a name of its package."""
    held = of_kodi()
    names = {name: dict(vars(module)) for name, module in held.items() if hasattr(module, "__path__")}
    yield
    for name in of_kodi().keys() - held.keys():
        del sys.modules[name]
    sys.modules.update(held)
    for package, before in names.items():
        inside = vars(held[package])
        for name in [name for name in inside if f"{package}.{name}" == getattr(inside[name], "__name__", None)]:
            del inside[name]
        inside.update({name: value for name, value in before.items() if isinstance(value, ModuleType)})


modules_of_one_file = pytest.fixture(no_module_left_behind, scope="module", autouse=True)
modules_of_one_test = pytest.fixture(no_module_left_behind, autouse=True)


@pytest.fixture(scope="session")
def skin_out(tmp_path_factory):
    """Only to read: all tests share it, those of the other processes too."""
    from builder import assemble
    out = tmp_path_factory.mktemp("skin")
    if not IS_WORKER:
        assemble.build(out)
        return out
    from filelock import FileLock
    shared = tmp_path_factory.getbasetemp().parent / "skin"
    with FileLock(f"{shared}.lock"):
        if not shared.exists():
            assemble.build(out)
            out.rename(shared)
    return shared


@pytest.fixture(scope="session")
def skin_built(skin_out):
    return skin_out / "skin.lexmedia"


@pytest.fixture(scope="session")
def playing_screen(skin_built):
    from test_kodi_skin_next_episode import window
    return window(skin_built, "MyPlaylist.xml")


@pytest.fixture(scope="session")
def scale():
    from builder.template import SCALE
    return SCALE


@pytest.fixture
def area(monkeypatch, tmp_path):
    """The open search with "cat" typed, over a small library with a cat of every kind."""
    for name in ("xbmc", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    module = importlib.import_module("lexmedia.area_library")
    hidden = set()
    libraries_are(monkeypatch, module, hidden=hidden)
    props, calls, builtins = {}, [], []
    field = ["cat"]
    cast = lambda name: [{"name": f"Cat {name}", "thumbnail": ""}, {"name": "Cat Shared", "thumbnail": ""}]
    movies = [{"movieid": 1, "title": "Cat movie", "file": "/media/films/Cat.mkv", "tag": [], "cast": cast("Movie"), "art": {}},
              {"movieid": 2, "title": "Cat cartoon", "file": "/media/films/Another Cat.mkv", "tag": ["Cartoons"], "cast": cast("Cartoon"), "art": {}}]
    shows = [{"tvshowid": 3, "title": "Cat show", "cast": cast("Show"), "art": {}}]
    episodes = [{"episodeid": 4, "tvshowid": 3, "title": "Cat episode", "showtitle": "Cat show", "season": 1, "episode": 1,
                 "file": "/fixtures/Video/TV Shows/Cat/S1E1.mkv", "art": {}}]
    stations = [{"channelid": 5, "label": "Cat FM"}]
    songs = [{"songid": 8, "title": "Cat song", "artist": ["Cat Whiskerton"], "artistid": [6], "album": "Cat album", "albumid": 7, "thumbnail": "",
              "file": "/media/music/Cat.mp3"}]
    library = FakeKodi(movies, shows, episodes, stations, songs)

    def call(method, params):
        calls.append(method)
        return library.call(method, params)

    monkeypatch.setattr(module, "flag", hidden.__contains__)
    monkeypatch.setattr(module, "place", lambda key: props.get(key, ""))
    monkeypatch.setattr(module, "put", lambda key, value: props.__setitem__(key, value or ""))
    monkeypatch.setattr(module, "typed_text", lambda: field[0])
    window = SimpleNamespace(getProperty=lambda name: props.get(name[3:], ""), setProperty=lambda name, value: props.__setitem__(name[3:], value), clearProperty=lambda name: props.pop(name[3:], None))
    monkeypatch.setattr(module.kodi, "home", lambda: window)
    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.kodi, "call_each", lambda method, many: [module.kodi.call(method, params) for params in many])
    monkeypatch.setattr(module.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(module.xbmcvfs, "translatePath", lambda path: str(tmp_path), raising=False)
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: False), raising=False)
    monkeypatch.setattr(module.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(module.xbmc, "LOGWARNING", 2, raising=False)
    monkeypatch.setattr(module.xbmc, "sleep", lambda milliseconds: None, raising=False)
    from lexmedia import area_music
    monkeypatch.setattr(area_music, "music_scope", lambda: SCOPE)
    monkeypatch.setattr(module.wrap, "faces", lambda: {"Regular": module.wrap.Face({})})
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)", raising=False)
    monkeypatch.setattr(module.xbmc, "executebuiltin", builtins.append, raising=False)
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    monkeypatch.setattr(module, "SEARCH_CACHE", (None, b"", {}))
    monkeypatch.setattr(module, "SEARCH_INDEX", {})
    monkeypatch.setattr(module, "SEARCH_DETAILS", {})
    return SimpleNamespace(module=module, hidden=hidden, props=props, calls=calls, asked=library.asked, field=field, builtins=builtins, episodes=episodes,
                           library=library, music=area_music, names=lambda: module.usable_names(module.search_key("")))


@pytest.fixture
def menu(area, monkeypatch):
    """The item menu over the results: Kodi looks controls up in the dialog on top, so the search field reads as empty."""
    opened = {"System.HasVisibleModalDialog"}
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition in opened)
    monkeypatch.setattr(area.module, "typed_text", lambda: "" if "System.HasVisibleModalDialog" in opened else area.field[0])
    return opened


@pytest.fixture
def names(tmp_path, monkeypatch):
    """Writes the names file for these songs, read by threes, and searches it."""
    from lexmedia import music_names, tag_music
    monkeypatch.setattr(tag_music, "BLOCK", 3)
    path = tmp_path / music_names.FILE

    def write(songs, scope=SCOPE):
        library = FakeKodi(songs=songs)
        stamp = music_names.stamp(library.call, scope)
        assert music_names.build(path, stamp, tag_music.song_blocks(library.call, music_names.FIELDS), scope)
        assert music_names.usable(path, scope) == stamp
        return library

    return SimpleNamespace(path=path, write=write, find=lambda typed: music_names.find(path, typed, lambda: False))
