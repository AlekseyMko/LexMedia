"""Kodi keeps the properties of the Home window when another profile is loaded, and starts the service of the helper again. It does that after an
update of the helper too, and then the library on screen stays as it is."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fake_kodi_library import FakeKodi
from test_helper_python_3_8 import Properties

LEXMEDIA, ESTUARY = "skin.lexmedia", "skin.estuary"
RUNS = ("refresh",)
FILMS, SHOWS = {"genre": ["anna drama"]}, {"genre": ["boris comedy"]}


def library_of(name, number):
    """Everything in it has the name of its profile."""
    film = {"movieid": number, "title": f"{name} film", "year": 2020, "file": f"/{name}/films/film.mkv", "genre": [f"{name} genre"], "art": {}, "tag": [], "runtime": 100,
            "resume": {"position": 50, "total": 100}, "lastplayed": "2026-01-01 10:00:00"}
    song = {"songid": number, "title": f"{name} song", "artist": [name], "artistid": [number], "albumartist": [name], "album": f"{name} album", "albumid": number,
            "file": f"/{name}/music/song.mp3", "thumbnail": "", "dateadded": "2026-01-01 10:00:00", "genre": [], "genreid": [], "track": 1, "duration": 10, "year": 2020}
    return FakeKodi(movies=[film], songs=[song], sources=(f"/{name}/films/",))


class Home(Properties):
    """`changes` has what is written, with None for what is cleared."""

    def __init__(self, changes):
        super().__init__()
        self.changes = changes

    def setProperty(self, name, value):
        super().setProperty(name, value)
        self.changes.append((name, value))

    def clearProperty(self, name):
        super().clearProperty(name)
        self.changes.append((name, None))


class Kodi:
    def __init__(self, folder):
        self.changes, self.name = [], ""
        self.home, self.folder, self.skin, self.waits, self.meanwhile = Home(self.changes), folder, LEXMEDIA, 0, None
        self.libraries = {name: library_of(name, number) for number, name in enumerate(("anna", "boris"), 1)}
        self.strings, self.log = {}, []
        self.loads("anna")

    def loads(self, profile):
        self.profile = profile
        self.data.mkdir(parents=True, exist_ok=True)

    @property
    def data(self):
        return self.folder / self.profile / "addon_data/script.lexmedia"

    def waited(self, _=0):
        """Without `meanwhile` Kodi ends at the first wait."""
        self.waits += 1
        if self.meanwhile:
            self.meanwhile()
        return not self.meanwhile

    def translated(self, path):
        return str(self.folder / self.profile) + "/" + path.partition("special://profile/")[2]

    def answer(self, request):
        method, params = request["method"], request["params"]
        if method == "Settings.GetSkinSettings":
            return {"id": request["id"], "result": {}}
        if method == "Settings.GetSkinSettingValue":
            return {"id": request["id"], "error": {"code": -32602, "message": "Invalid params."}}
        self.log.append(method)
        if method in ("VideoLibrary.GetInProgressTVShows", "VideoLibrary.GetMovieSets"):
            return {"id": request["id"], "result": {}}
        if "inprogress" in json.dumps(params):  # the only film is
            params = {name: value for name, value in params.items() if name != "filter"}
        if method == "Files.GetDirectory":
            return {"id": request["id"], "result": {"files": [{"file": f"{params['directory']}{self.profile} list.m3u"}]}}
        if method == "Files.GetSources":
            return {"id": request["id"], "result": {"sources": [{"label": f"{self.profile} films", "file": f"/{self.profile}/films/"}]}}
        params = {name: value for name, value in params.items() if name != "sort"}
        return {"id": request["id"], "result": self.libraries[self.profile].call(method, params)}

    def json_rpc(self, text):
        asked = json.loads(text)
        return json.dumps([self.answer(one) for one in asked] if isinstance(asked, list) else self.answer(asked))

    def filters(self):
        return json.loads((self.data / "filters.json").read_text())

    def keeps(self, name, content):
        (self.data / name).write_text(json.dumps(content))

    def left_of(self, name):
        return sorted(key for key, value in self.home.items() if name in key + value)


@pytest.fixture
def kodi(tmp_path):
    return Kodi(tmp_path)


@pytest.fixture
def helper(kodi, monkeypatch):
    """`loaded` is the helper as a new interpreter has it, `serves` its service until it hears calls for the first time."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

    def loaded():
        for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
            del sys.modules[name]
        for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            monkeypatch.setitem(sys.modules, name, Mock())
        xbmc, gui = sys.modules["xbmc"], sys.modules["xbmcgui"]
        xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, _=0: kodi.waited(), "abortRequested": lambda self: False})
        xbmc.getSkinDir = lambda: kodi.skin
        xbmc.getCondVisibility = lambda _: False
        xbmc.getInfoLabel = lambda name: kodi.name or kodi.profile if name == "System.ProfileName" else kodi.strings.get(name, "")
        xbmc.sleep = lambda milliseconds: kodi.changes.append(("sleep", milliseconds))
        xbmc.getLocalizedString = str
        xbmc.getLanguage = lambda _: "English"
        xbmc.executeJSONRPC = kodi.json_rpc
        gui.Window = lambda _: kodi.home
        gui.WindowXMLDialog = object
        sys.modules["xbmcvfs"].translatePath = kodi.translated
        from lexmedia import area_home, area_library, area_music, area_shared, listener, main, profile_marks

        monkeypatch.setattr(listener.own_keys, "Keys", Mock())
        monkeypatch.setattr(area_library.wrap, "faces", lambda: dict.fromkeys(("Regular", "Bold"), area_library.wrap.Face({})))  # the build measures the letters
        monkeypatch.setattr(listener.Listener, "start", lambda _, arguments: arguments[0] in RUNS and main.run(arguments))
        return SimpleNamespace(home=area_home, library=area_library, music=area_music, shared=area_shared, listener=listener, main=main, marks=profile_marks)

    def serves():
        helper = loaded()
        helper.listener.serve()
        return helper

    yield SimpleNamespace(loaded=loaded, serves=serves)
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        del sys.modules[name]


def used(kodi, helper):
    """What a viewer leaves behind on the Home window: the tabs of the libraries, a page, folders, Files and Music."""
    library, music = helper.library, helper.music
    library.SEASON_CHIPS.update(show="7", rows=[{"name": f"anna season {number}", "number": str(number), "id": str(number)} for number in range(3)])
    library.write_seasons(0, library.put)
    library.put("p.id", "7")
    kodi.strings["Container.FolderPath"] = "/anna/films/2020/"
    helper.shared.write_file_way()
    kodi.strings.clear()
    library.apply_filters("movies", FILMS)
    library.genres()
    library.playlists_tab()
    library.show_tree()
    library.enter_folder("/anna/films/", "anna films", "/anna/", 2)
    library.keep_pages(json.dumps([{"kind": "movie", "id": "1", "name": "anna film"}]))
    library.put("from", "home")
    library.keep_pages(json.dumps([{"kind": "movie", "id": "1", "name": "anna film"}]))
    library.two_lines()
    music.with_covers([{"path": "/anna/music/", "cover": ""}])
    music.hand_over([{"label": "anna music", "path": "/anna/music/", "cover": ""}])
    music.music_tree()
    music.start_page("/anna/music/", "anna music")
    music.remember_source("anna album", "/anna/music/", "/anna/music/song.mp3")
    music.tell(page_artist="anna", page_cover="/anna/cover.jpg", page_text="anna", page_station="anna", page_q1="/anna/1.jpg", page_songs="1", left_music="/anna/music/", left_radio="/anna/recordings/", station_open="/anna/recordings/", session="/anna/music/song.mp3", last="music", last_title="song")


@pytest.mark.parametrize("skin", [LEXMEDIA, ESTUARY])
def test_nothing_of_the_profile_before_is_left(kodi, helper, skin):
    used(kodi, helper.serves())
    before = kodi.left_of("anna")
    assert {"lm.season.2.name", "lm.files.path", "lm.files.way", "lm.page.artist","lm.albums.0.label", "lm.continue.0.label", "lm.genre.0.name", "lm.tree.0.name", "lm.mtree.0.name", "lm.plist.0.name", "lm.pages.home", "lm.chosen.movies"} <= set(before)
    kodi.loads("boris")
    kodi.skin = skin
    helper.serves()
    cards = [name for name in kodi.left_of("anna") if name.startswith(("lm.albums.", "lm.continue."))]  # none is seen, see test_home_of_another_profile
    assert [name for name in kodi.left_of("anna") if name not in cards] == [] and (skin == ESTUARY or not cards)
    marks = ("albums", "albums.listed", "continue", "continue.listed", "genre.library", "tree.library", "tree.count", "mtree.count", "plist.count", "folder.at", "folder.page",
             "filters.movies", "tab.owner", "two.density", "last", "page.path", "page.songs", "pages", "held.movies", "p.id", "files.media")
    if skin == ESTUARY:
        assert [name for name in marks if kodi.home.get(f"lm.{name}")] == []
    else:
        assert kodi.home["lm.albums.0.label"] == "boris album" and kodi.home["lm.albums.0.dbid"] == "2"


def test_an_update_of_the_helper_leaves_the_open_library_as_it_is(kodi, helper):
    used(kodi, helper.serves())
    kodi.skin = ESTUARY  # so that nothing is written anew
    before = dict(kodi.home)
    helper.serves()
    assert kodi.home == before


def test_a_filter_is_kept_beside_those_of_its_own_profile(kodi, helper):
    helper.serves().library.apply_filters("movies", FILMS)
    kodi.loads("boris")
    kodi.keeps("filters.json", {"shows": SHOWS})
    helper.serves().library.apply_filters("own1", {"unwatched": "yes"})
    assert kodi.filters() == {"shows": SHOWS, "own1": {"unwatched": "yes"}}
    kodi.loads("anna")
    assert kodi.filters() == {"movies": FILMS}


def test_a_filter_chosen_before_the_service_is_there_does_not_bring_those_of_the_profile_before(kodi, helper):
    helper.serves().library.apply_filters("movies", FILMS)
    kodi.loads("boris")
    kodi.keeps("filters.json", {"shows": SHOWS})
    helper.loaded().library.apply_filters("own1", {"unwatched": "yes"})
    assert kodi.filters() == {"shows": SHOWS, "own1": {"unwatched": "yes"}}


@pytest.mark.parametrize("broken", [b"{", b"\xff\xfe"])
def test_a_filter_is_kept_over_a_broken_file(kodi, helper, broken):
    (kodi.data / "filters.json").write_bytes(broken)
    helper.serves().library.apply_filters("movies", FILMS)
    assert kodi.filters() == {"movies": FILMS}


def test_a_library_that_was_open_before_the_service_gets_the_filters_of_its_profile(kodi, helper):
    """It asks for them only as it opens, and nobody has heard that."""
    first = helper.serves()
    first.library.apply_filters("movies", FILMS)
    first.library.filters_back()
    kodi.loads("boris")
    kodi.keeps("filters.json", {"shows": SHOWS})
    library = helper.serves().library
    assert (library.chosen_filters("movies"), library.chosen_filters("shows")) == ({}, SHOWS)
    assert "boris" in kodi.home["lm.where.shows"] and kodi.home["lm.filters.shows"] == "1"


ALBUMS, FOLDERS = "plugin://script.lexmedia/albums", "plugin://script.lexmedia/folders"


@pytest.fixture
def lists(kodi, helper):
    """The lists of Music and of the folders, which run in a script of their own. The profile has just been loaded and the service is not there."""
    used(kodi, helper.serves())
    kodi.loads("boris")
    lists = helper.loaded()
    lists.seen, kodi.waits, kodi.meanwhile = [], 0, lambda: None

    def page(_):
        lists.seen.append(lists.library.place("left.music"))
        lists.music.hand_over([{"label": "boris music", "path": "/boris/music/", "cover": ""}])
        return []

    lists.main.area_music.PAGES["albums"] = lists.main.area_library.PAGES["folders"] = page
    return lists


@pytest.mark.parametrize("address", [ALBUMS, FOLDERS])
def test_a_list_waits_until_the_service_has_cleared_the_window(kodi, helper, lists, address):
    kodi.meanwhile = lambda: kodi.waits == 3 and lists.marks.forget_another()
    lists.main.directory(address, 1, "")
    assert (lists.seen, kodi.waits) == ([""], 3)
    kodi.meanwhile = None
    helper.serves()
    assert "boris music" in kodi.home["lm.mtree.first"], "the service has taken it away again"


def test_a_list_never_clears_the_window_and_waits_once_for_a_service_that_does_not_come(kodi, lists):
    lists.main.directory(ALBUMS, 1, "")
    assert (lists.seen, kodi.waits) == (["/anna/music/"], lists.marks.SERVICE_STEPS) and lists.marks.SERVICE_STEPS * lists.main.area_music.kodi.WAIT_STEP_MS <= 5000
    lists.main.directory(FOLDERS, 1, "")
    assert len(lists.seen) == 2 and kodi.waits == lists.marks.SERVICE_STEPS


@pytest.mark.parametrize("owner", ["", "own"])
def test_a_list_waits_for_nobody_else(kodi, lists, owner):
    kodi.home["lm.profile"] = owner and lists.marks.loaded()
    lists.main.directory(ALBUMS, 1, "")
    assert len(lists.seen) == 1 and kodi.waits == 0


def test_a_list_that_is_not_read_after_a_scan_does_not_wait(kodi, lists):
    lists.main.same_list.scan_begun()
    lists.main.directory(ALBUMS, 1, "")
    assert lists.seen == [] and kodi.waits == 0


def test_during_a_scan_a_list_that_is_there_already_asks_nothing_of_the_interface(kodi, helper, monkeypatch):
    lists = helper.loaded()
    monkeypatch.setattr(lists.main.same_list, "again", lambda _: ["row"])
    monkeypatch.setattr(lists.main.area_music.kodi, "home", Mock(side_effect=AssertionError))
    lists.main.directory("plugin://script.lexmedia/folders", 1, "")
    sys.modules["xbmcplugin"].addDirectoryItems.assert_called_once_with(1, ["row"], 1)


@pytest.mark.parametrize("skin", [LEXMEDIA, ESTUARY])
def test_the_folders_of_the_radio_are_there_whatever_the_skin(kodi, helper, skin):
    """Estuary can give way to LexMedia later, and the service does not start again then."""
    kodi.skin = skin
    kodi.keeps("library-folders.json", {"radio": ["/anna/radio/"]})
    helper.serves()
    assert kodi.home["lm.folders.radio"] == "1"
    kodi.loads("boris")
    helper.serves()
    assert not kodi.home["lm.folders.radio"]


@pytest.mark.parametrize("skin, had, lays", [(ESTUARY, False, True), (ESTUARY, True, False), (LEXMEDIA, False, False)])
def test_the_sections_of_a_fresh_install_are_laid_down_before_the_skin_is_loaded(kodi, helper, skin, had, lays):
    """With LexMedia as the skin a missing file only says that Kodi has not written it yet."""
    kodi.skin, file = skin, Path(kodi.translated("special://profile/addon_data/skin.lexmedia/settings.xml"))
    if had:
        file.parent.mkdir(parents=True)
        file.write_text("<settings/>")
    helper.serves()
    assert (file.exists() and '<setting id="home_place_2" type="string">shows</setting>' in file.read_text()) == lays
