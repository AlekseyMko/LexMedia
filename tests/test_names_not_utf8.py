"""A file of an old disk can have a name that is not UTF-8. Python holds such bytes as lone surrogates, and Kodi 21 ends when a text with one of them reaches its
windows, items or files (swig.cpp, PyXBMCGetUnicodeString). It takes the same name as bytes. The stand-ins here do as Kodi does."""
import importlib
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from test_kodi_skin_queue_edits import LIB, music_area, saved  # noqa: F401

RAW = b"/music/Caf\xe9/"
ODD = RAW.decode("utf-8", "surrogateescape")


def taken(value):
    """What Kodi holds afterwards. UnicodeEncodeError stands for the end of Kodi."""
    return (value if isinstance(value, bytes) else str(value).encode()).decode("utf-8", "surrogateescape")


@pytest.fixture
def door(monkeypatch):
    class Window:
        def __init__(self, number=0):
            self.held = {}

        def setProperty(self, name, value):
            self.held[taken(name)] = taken(value)

    class ListItem:
        def __new__(cls, label="", label2="", path="", offscreen=False):
            item = object.__new__(cls)
            item.label, item.label2, item.path, item.held = taken(label), taken(label2), taken(path), {}
            return item

        def setProperty(self, name, value):
            self.held[name] = taken(value)

        def setProperties(self, values):
            self.held.update({name: taken(value) for name, value in values.items()})

        def setArt(self, values):
            self.held.update({name: taken(value) for name, value in values.items()})

    told = []
    plugin = SimpleNamespace(addDirectoryItems=lambda handle, items, count: told.extend(taken(path) for path, _, _ in items), setPluginCategory=lambda _, name: told.append(taken(name)))
    files = SimpleNamespace(**{name: lambda path, *more: (taken(path), *more) for name in ("exists", "delete", "listdir", "File", "Stat")})
    gui = SimpleNamespace(Window=Window, ListItem=ListItem)
    for name, module in (("xbmcgui", gui), ("xbmcvfs", files), ("xbmcplugin", plugin)):
        monkeypatch.setitem(sys.modules, name, module)
    package = ModuleType("odd_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    importlib.import_module("odd_fixture.odd_names").let_in()
    yield SimpleNamespace(gui=gui, files=files, plugin=plugin, told=told)
    for name in [name for name in sys.modules if name.startswith("odd_fixture.")]:
        sys.modules.pop(name)


def test_kodi_gets_the_name_as_the_disk_has_it(door):
    window, item = door.gui.Window(10000), door.gui.ListItem("Café", path=ODD)
    window.setProperty("lm.page.path", ODD)
    item.setProperty("folder", ODD)
    item.setProperties({"at": ODD})
    item.setArt({"thumb": ODD + "folder.jpg"})
    assert window.held == {"lm.page.path": ODD} and (item.label, item.path) == ("Café", ODD)
    assert item.held == {"folder": ODD, "at": ODD, "thumb": ODD + "folder.jpg"}
    door.plugin.addDirectoryItems(1, [(ODD, item, True)], 1)
    door.plugin.setPluginCategory(1, ODD)
    assert door.told == [ODD, ODD]


@pytest.mark.parametrize("ask", ["exists", "delete", "listdir", "File", "Stat"])
def test_the_files_of_such_a_folder_can_be_asked_for(door, ask):
    assert getattr(door.files, ask)(ODD, "w") == (ODD, "w")


def test_other_names_stay_text(door):
    from odd_fixture.text import raw
    assert raw("/music/Каfé/") == "/music/Каfé/" and raw("") == "" and raw(ODD) == RAW


def test_the_name_on_screen_has_the_letter_kodi_shows(music_area):  # noqa: F811
    area, _ = music_area
    assert area.music.path_title(ODD) == "Café" and area.native_folder_tile(ODD)["path"] == ODD


def test_the_queue_with_such_a_song_is_kept(music_area):  # noqa: F811
    area, player = music_area
    player.files[3] = ODD + "01 Song \udce9.mp3"
    area.keep("queue")
    assert saved(area)[0] == tuple(player.files) or list(saved(area)[0]) == player.files


def test_such_a_folder_can_be_chosen(music_area):  # noqa: F811
    area, _ = music_area
    area.write_json("probe.json", {"folder": ODD})
    assert area.read_json("probe.json") == {"folder": ODD} and json.loads(area.data_file("probe.json").read_bytes()) == {"folder": ODD}


@pytest.mark.parametrize("entry", ["plugin.py", "service.py"])
def test_both_ways_into_the_helper_open_the_door(entry):
    assert "odd_names.let_in()" in (LIB.parents[2] / entry).read_text()


def test_a_film_in_such_a_folder_leaves_the_folders_of_films_whole():
    from urllib.parse import parse_qsl, urlencode
    from lexmedia import category_paths, text
    at = ODD + "\udce9 & Кино #1/"
    assert text.from_address(text.in_address(at)) == at
    assert dict(parse_qsl(urlencode({"at": at}, errors="surrogateescape"), errors="surrogateescape")) == {"at": at}
    assert category_paths.roots([category_paths.joined([ODD, "/films/"])]) == category_paths.roots([ODD, "/films/"])
