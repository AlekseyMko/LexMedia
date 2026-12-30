"""A file of an old disk can have a name that is not UTF-8. Python holds such bytes as lone surrogates, and Kodi 21 ends when a text with one of them reaches its
windows, items or files (swig.cpp, PyXBMCGetUnicodeString). It takes the same name as bytes. The stand-ins here do as Kodi does."""
import importlib
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from test_kodi_skin_file_safety import area as library  # noqa: F401
from test_kodi_skin_queue_edits import LIB, music_area, saved  # noqa: F401

RAW = b"/music/Caf\xe9/"
ODD = RAW.decode("utf-8", "surrogateescape")


def taken(value):
    """What Kodi holds afterwards. UnicodeEncodeError stands for the end of Kodi."""
    return (value if isinstance(value, bytes) else str(value).encode()).decode("utf-8", "surrogateescape")


def taken_whole(value):
    return [taken(one) for one in value] if isinstance(value, (list, tuple)) else taken(value) if isinstance(value, (str, bytes)) else value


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

        def getMusicInfoTag(self):
            return Strict(told)

        getVideoInfoTag = getMusicInfoTag

    class Strict:
        """Tags or a dialog: what they are given goes to `said`."""

        def __init__(self, said):
            self.said = said

        def __getattr__(self, name):
            return lambda *given, **named: self.said.append((name, *(taken_whole(one) for one in given), *(taken_whole(one) for one in named.values())))

    told = []
    given_up = 2

    def rows(handle, items, count):
        told.extend(taken(path) for path, _, _ in items)
        return handle != given_up

    plugin = SimpleNamespace(addDirectoryItems=rows, setPluginCategory=lambda _, name: told.append(taken(name)))
    files = SimpleNamespace(**{name: lambda path, *more: (taken(path), *more) for name in ("exists", "delete", "listdir", "File", "Stat", "translatePath")})
    gui = SimpleNamespace(Window=Window, ListItem=ListItem, Dialog=lambda: Strict(told))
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
    assert door.told == [ODD, "/music/Café/"]


def test_kodis_word_on_whether_it_still_takes_rows_comes_through(door):
    """main.end leaves without the end of the list when it does not."""
    assert door.plugin.addDirectoryItems(1, [], 0) is True and door.plugin.addDirectoryItems(2, [], 0) is False


@pytest.mark.parametrize("ask", ["exists", "delete", "listdir", "File", "Stat", "translatePath"])
def test_the_files_of_such_a_folder_can_be_asked_for(door, ask):
    assert getattr(door.files, ask)(ODD, "w") == (ODD, "w")


def test_tags_and_dialogs_show_the_name_and_open_the_path(door):
    tag = door.gui.ListItem("a", path=ODD).getVideoInfoTag()
    tag.setTitle(ODD)
    tag.setGenres(["Rock", ODD])
    tag.setFilenameAndPath(ODD)
    tag.setYear(1999)
    door.gui.Dialog().yesno("Delete?", ODD, yeslabel="Yes")
    door.gui.Dialog().browse(0, "Folder", "files", defaultt=ODD)
    door.gui.Dialog().contextmenu([ODD])
    seen = "/music/Café/"
    assert door.told == [("setTitle", seen), ("setGenres", ["Rock", seen]), ("setFilenameAndPath", ODD), ("setYear", 1999), ("yesno", "Delete?", seen, "Yes"),
                         ("browse", 0, "Folder", "files", ODD), ("contextmenu", [seen])]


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


@pytest.mark.parametrize("position", [None, 2])
def test_such_songs_go_into_the_queue_in_their_order(music_area, monkeypatch, position):  # noqa: F811
    """JSON-RPC refuses them, and the whole call with them."""
    area, _ = music_area
    done, odd = [], ODD + "1.mp3"

    def call(method, params):
        assert all(item["file"] == item["file"].encode("utf-8", "replace").decode() for item in params["item"]), "Invalid params."
        done.append((method, params.get("position"), [item["file"] for item in params["item"]]))

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "put", lambda songs, at: done.append(("put", at, [song["file"] for song in songs])))
    area.into_queue([{"file": "/a.mp3"}, {"file": "/b.mp3"}, {"file": odd}, {"file": "/c.mp3"}], position)
    method = "Playlist.Add" if position is None else "Playlist.Insert"
    at = (lambda more: None) if position is None else (lambda more: position + more)
    assert done == [(method, at(0), ["/a.mp3", "/b.mp3"]), ("put", at(2), [odd]), (method, at(3), ["/c.mp3"])]


def test_the_queue_gets_the_name_of_such_a_song_as_the_disk_has_it(music_area, monkeypatch):  # noqa: F811
    area, player = music_area
    added = []
    monkeypatch.setattr(area.xbmc, "PlayList", lambda _: SimpleNamespace(add=lambda file, item, at: added.append((taken(file), at))), raising=False)
    monkeypatch.setattr(area.xbmc, "PLAYLIST_MUSIC", 0, raising=False)
    monkeypatch.setattr(area.xbmcgui, "ListItem", lambda *_, **__: SimpleNamespace(), raising=False)
    player.helper_put([{"file": ODD + "1.mp3"}, {"file": "/b.mp3"}], None)
    assert added == [(ODD + "1.mp3", -1), ("/b.mp3", -1)]


def test_the_last_song_is_kept_when_it_has_such_a_name(music_area):  # noqa: F811
    area, _ = music_area
    area.write_last(kind="music", file=ODD + "1.mp3", title="Café", artist="", cover=ODD + "folder.jpg", source="", length=0)
    assert area.read_last()["file"] == ODD + "1.mp3"


@pytest.mark.parametrize("file, does", [("/films/A.mkv", 'PlayMedia("/films/A.mkv",resume)'), (ODD + "A.mkv", {"item": {"movieid": 7}, "options": {"resume": True}})])
def test_a_film_with_such_a_name_is_played_by_its_number(library, file, does):  # noqa: F811
    """A builtin raises on it, and the press on Play does nothing."""
    done = []
    library.xbmc.executebuiltin = done.append
    library.kodi.call.side_effect = lambda method, params: done.append(params) if method == "Player.Open" else {"moviedetails": {"file": file}}
    library.play_file(file, "movie", "7", True)
    assert done == [does]


def test_the_card_of_a_playlist_with_such_a_name_can_be_read_and_opened():
    from lexmedia import playlists
    (one,) = playlists.listed(["Caf\udce9.m3u"])
    card = playlists.card(one, 3, "en")
    assert card["name"] == "Café" and card["file"] == "Caf\udce9.m3u"
