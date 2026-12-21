import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"


class QueuePlayer:
    def __init__(self):
        self.files = [f"/fixtures/Music/Jazz/{n:03}.flac" for n in range(120)]
        self.at = 12
        self.audio = True
        self.radio = False
        self.properties = {}
        self.calls = []
        self.row = 15

    def visible(self, condition):
        return {"Player.HasAudio": self.audio, "PVR.IsPlayingRadio": self.radio}.get(condition, False)

    def label(self, name):
        return {"Playlist.Length(music)": str(len(self.files)), "Container(50).CurrentItem": str(self.row + 1),
                "Player.FilenameAndPath": "pvr://station" if self.radio else self.files[self.at] if self.audio else "",
                "Window(home).Property(lm.queue.at)": self.getProperty("lm.queue.at")}.get(name, "")

    def getProperty(self, name):
        return self.properties.get(name, "")

    def setProperty(self, name, value):
        self.properties[name] = value

    def clearProperty(self, name):
        self.properties.pop(name, None)

    def call(self, method, params):
        self.calls.append(method)
        if method == "Playlist.GetItems":
            return {"items": [{"file": file} for file in self.files]}
        if method == "Player.GetProperties":
            return {"position": -1 if self.radio else self.at}
        if method == "Playlist.Remove":
            row = params["position"]
            self.files.pop(row)
            if not self.radio and row < self.at:
                self.at -= 1
        elif method == "Playlist.Clear":
            self.files.clear()
        elif method == "Playlist.Swap":
            a, b = params["position1"], params["position2"]
            self.files[a], self.files[b] = self.files[b], self.files[a]
        elif method in {"Player.Stop", "Player.GoTo", "Player.Open"}:
            assert not self.radio, "a music queue edit must not change the radio"
            if method == "Player.Stop":
                self.audio = False
            elif method == "Player.GoTo":
                self.at = params["to"]
        return "OK"

    def put(self, songs, position):
        index = position if position is not None else len(self.files)
        self.files[index:index] = [song["file"] for song in songs]

    def builtin(self, command, wait=False):
        if command in {"Action(MoveItemUp)", "Action(MoveItemDown)"}:
            target = self.row + (-1 if command.endswith("Up)") else 1)
            self.files[self.row], self.files[target] = self.files[target], self.files[self.row]
            self.row = target


@pytest.fixture
def music_area(monkeypatch, tmp_path):
    player = QueuePlayer()
    package = ModuleType("queue_edits_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    for submodule in ("area_library", "startup", "wrap"):
        monkeypatch.setitem(sys.modules, f"{package.__name__}.{submodule}", ModuleType(submodule))
    monkeypatch.setitem(sys.modules, f"{package.__name__}.kodi", SimpleNamespace(call=player.call, home=lambda: player))
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(getInfoLabel=player.label, getCondVisibility=player.visible, executebuiltin=player.builtin))
    monkeypatch.setitem(sys.modules, "xbmcgui", ModuleType("xbmcgui"))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda _: str(tmp_path)))
    area = importlib.import_module(f"{package.__name__}.area_music")
    monkeypatch.setattr(area, "put", player.put)
    area.keep()
    yield area, player
    for name in list(sys.modules):
        if name.startswith(package.__name__ + "."):
            sys.modules.pop(name)


def saved(area):
    return area.playback.restored(area.session_file().read_text())


def test_file_queue_builds_each_file_once_across_batches(music_area, monkeypatch):
    area, player = music_area
    files = player.files.copy()
    by_id = dict(enumerate(files[:100], 1))
    batches, queries = [], []

    def call(method, params):
        if method == "AudioLibrary.GetSongs":
            queries.append(params)
            return {"songs": [{"songid": song_id, "file": file} for song_id, file in by_id.items()]}
        if method == "Playlist.Add":
            batches.append(params["item"])
            player.files.extend(by_id[item["songid"]] if "songid" in item else item["file"] for item in params["item"])
        return player.call(method, params)

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Library.HasContent(music)" or player.visible(condition))
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    monkeypatch.setattr(area, "keep", lambda *_: None)
    area.queue_up(files)
    assert player.files == files
    assert queries == [{"properties": ["file"]}]
    assert batches == [[{"songid": song_id} for song_id in range(1, 51)],
                       [{"songid": song_id} for song_id in range(51, 101)] + [{"file": file} for file in files[100:]]]


def test_indexed_queue_appends_song_ids_in_batches_and_keeps_selected_index(music_area, monkeypatch):
    area, player = music_area
    files = player.files.copy()
    ids = list(range(100, 220))
    by_id = dict(zip(ids, files))
    batches, opened = [], []

    def call(method, params):
        if method == "Playlist.Add":
            batch = [item["songid"] for item in params["item"]]
            batches.append(batch)
            player.files.extend(by_id[song_id] for song_id in batch)
        if method == "Player.Open":
            opened.append(params["item"]["position"])
        return player.call(method, params)

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "put", lambda *_: pytest.fail("indexed tracks must use their Kodi song IDs"))
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    monkeypatch.setattr(area, "keep", lambda *_: None)
    area.queue_up(files, song_ids=ids, first=37)
    assert player.files == files
    assert batches == [ids[:50], ids[50:]]
    assert opened == [37]


@pytest.mark.parametrize("path,button,quick,action", [
    ("plugin://script.lexmedia/tagtracks?group=tracks", "512", False, "PreviousMenu"),
    ("plugin://script.lexmedia/tagtracks?group=tracks", "9980", False, "PreviousMenu"),
    ("plugin://script.lexmedia/albums?group=artists", "50", False, "PreviousMenu"),
    ("plugin://script.lexmedia/tagtracks?group=tracks", "51", True, "Back"),
    ("plugin://script.lexmedia/tagtracks?group=tracks&albums=7", "601", False, "Back"),
    ("/fixtures/Music/Classic Rock/", "601", False, "ParentDir"),
])
def test_group_root_back_leaves_music_but_child_and_quick_jump_use_native_back(music_area, monkeypatch, path, button, quick, action):
    area, _ = music_area
    labels = {"Container.FolderPath": path, "System.CurrentControlID": button}
    builtins = []
    monkeypatch.setattr(area, "label", lambda name: labels[name])
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: quick)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtins.append)
    area.music_back()
    assert builtins == [f"Action({action})"]


@pytest.mark.parametrize("opened,action", [
    ("/fixtures/Music/Classic Rock/", "Back"),
    ("/fixtures/Music/Classic Rock", "Back"),
    ("/fixtures/Music/", "ParentDir"),
    ("", "ParentDir"),
])
def test_folder_opened_from_another_screen_returns_there(music_area, monkeypatch, opened, action):
    area, _ = music_area
    labels = {"Container.FolderPath": "/fixtures/Music/Classic Rock/", "System.CurrentControlID": "601"}
    properties = {"lm.music.return": opened}
    builtins = []
    monkeypatch.setattr(area, "label", lambda name: labels[name])
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtins.append)
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: properties.get(name, "")))
    area.music_back()
    assert builtins == [f"Action({action})"]


def test_music_opened_from_outside_remembers_where_back_returns(music_area, monkeypatch):
    area, _ = music_area
    told, builtins = {}, []
    monkeypatch.setattr(area, "tell", lambda **values: told.update(values))
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtins.append)
    area.open_from_outside("/music/Album")
    assert told["music_return"] == "/music/Album/"
    assert builtins == ['ActivateWindow(Music,"/music/Album/",return)']


@pytest.mark.parametrize("opener", ["station", "now_playing"])
def test_station_and_playing_folder_open_from_outside(music_area, monkeypatch, opener):
    area, _ = music_area
    opened = []
    monkeypatch.setattr(area, "open_from_outside", opened.append)
    monkeypatch.setattr(area, "tell", lambda **values: None)
    if opener == "station":
        monkeypatch.setattr(area, "station_page", lambda name: "/radio/Nightride/")
        area.open_station("Nightride")
        assert opened == ["/radio/Nightride/"]
    else:
        monkeypatch.setattr(area, "playing_folder", lambda: "/music/Album")
        area.open_playing_folder()
        assert opened == ["/music/Album"]


def test_search_album_result_remembers_where_back_returns(music_area, monkeypatch):
    from lexmedia import area_library
    properties = {}
    monkeypatch.setattr(area_library.kodi, "home", lambda: SimpleNamespace(setProperty=properties.__setitem__))
    monkeypatch.setattr(area_library, "result_property", lambda row, name: {"kind": "album", "ident": "/music/Album"}[name])
    monkeypatch.setattr(area_library, "put", lambda *_: None)
    monkeypatch.setattr(area_library.xbmc, "executebuiltin", lambda *_: None)
    area_library.result(0)
    assert properties["lm.music.return"] == "/music/Album/"


def test_home_album_row_remembers_where_back_returns(skin_built):
    home = (skin_built / "xml/Home.xml").read_text()
    remember = home.index("SetProperty(lm.music.return,$ESCINFO[ListItem.Property(path)],home)")
    assert remember < home.index("ActivateWindow(Music,$ESCINFO[ListItem.Property(path)],return)", remember)


def test_header_back_circle_behaves_like_escape():
    window = (Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/windows/MyMusicNav.xml").read_text()
    assert "(617,88,'ArrowBack','LexMedia(music_back)'," in window
    assert "Action(ParentDir)" not in window


def test_restored_folder_goes_up_instead_of_leaving(music_area, monkeypatch):
    area, _ = music_area
    told = {}
    monkeypatch.setattr(area, "tell", lambda **values: told.update(values))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *_: None)
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: "/music/Album/"))
    area.restore("music")
    assert told["music_return"] == ""


@pytest.mark.parametrize("already_scanning,navigate_away",[(False, False), (True, False), (False, True)])
def test_music_refresh_scans_configured_root_and_refreshes_only_the_same_tagged_page(music_area, monkeypatch, already_scanning, navigate_away):
    area, _ = music_area
    path = "plugin://script.lexmedia/albums?group=artists"
    state = {"scanning": already_scanning, "path": path}
    calls = []

    def call(method, params):
        calls.append((method, params))
        assert method == "AudioLibrary.Scan"
        state["scanning"] = True
        return "OK"

    def builtin(command, *_):
        assert not state["scanning"]
        calls.append((command, {}))

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "label", lambda name: state["path"] if name == "Container.FolderPath" else "/my/music" if name == "Skin.String(music_root)" else "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: state["scanning"] if condition == "Library.IsScanningMusic" else condition == "Window.IsActive(music)")
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    area.refresh()
    expected = [] if already_scanning else [("AudioLibrary.Scan", {"directory": "/my/music/", "showdialogs": False})]
    assert calls == expected
    state["scanning"] = False
    if navigate_away:
        state["path"] = "/fixtures/Music/Classic Rock/"
    area.music_scanned()
    area.music_scanned()
    if not navigate_away:
        expected.append(("Container.Refresh", {}))
    assert calls == expected


def test_folder_refresh_still_reloads_skin_for_a_changed_cover(music_area, monkeypatch):
    area, _ = music_area
    calls = []
    labels = {"Container.FolderPath": area.music.ALBUMS, "Skin.String(music_root)": "/my/music"}
    monkeypatch.setattr(area, "label", lambda name: labels[name])
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)) or "OK")
    monkeypatch.setattr(area, "Albums", object)
    monkeypatch.setattr(area, "albums_tiles", lambda folder, albums: [{"cover": "/my/music/folder.jpg"}])
    monkeypatch.setattr(area, "drop_replaced_textures", lambda covers: covers == ["/my/music/folder.jpg"])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: calls.append((command, {})))
    area.refresh()
    assert calls == [("AudioLibrary.Scan", {"directory": "/my/music/", "showdialogs": False}), ("ReloadSkin()", {})]


def test_listener_dispatches_music_scan_finished(music_area, monkeypatch):
    area, _ = music_area
    package = area.__package__
    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(area.xbmc, "Monitor", object, raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: "skin.lexmedia", raising=False)
    listener = importlib.import_module(f"{package}.listener").Listener()
    dispatched = []
    monkeypatch.setattr(listener, "start", dispatched.append)
    listener.onScanFinished("music")
    assert not dispatched
    area.kodi.home().setProperty("lm.music.refresh", "plugin://script.lexmedia/albums?group=artists")
    listener.onScanFinished("music")
    assert dispatched == [["music_scanned"]]


@pytest.mark.parametrize("after", [True, False])
def test_addition_persists_while_same_song_plays(music_area, after):
    area, player = music_area
    area.enqueue([{"file": "/fixtures/Music/New.flac"}], after)
    assert saved(area) == (player.files, player.at, 0)


def test_failed_queue_read_keeps_last_session(music_area, monkeypatch):
    area, player = music_area
    before = saved(area)
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {})
    area.keep("queue")
    assert saved(area) == before


def test_clear_upcoming_persists_without_stopping_the_current_song(music_area):
    area, player = music_area
    current = player.files[player.at]
    area.queue_clear()
    assert player.files[-1] == current
    assert saved(area) == (player.files, player.at, 0)
    assert player.audio


def test_removing_last_song_forgets_the_session(music_area):
    area, player = music_area
    player.files = [player.files[player.at]]
    player.at = 0
    area.keep()
    area.remove_row(0)
    assert not area.session_file().exists()


@pytest.mark.parametrize("row", [0, 12, 118])
def test_removing_waiting_song_never_disturbs_radio(music_area, row):
    area, player = music_area
    player.radio = True
    area.music_wait()
    area.remove_row(row)
    at = 11 if row < 12 else 12
    assert player.radio and player.audio
    assert len(player.files) == 119
    assert player.getProperty("lm.queue.at") == str(at)
    assert saved(area) == (player.files, at, 0)


def test_removing_only_waiting_song_forgets_the_session_and_leaves_radio(music_area):
    area, player = music_area
    player.files = [player.files[player.at]]
    player.at = 0
    area.keep()
    player.radio = True
    area.music_wait()
    area.remove_row(0)
    assert player.radio and player.audio
    assert not player.files and not area.session_file().exists()
    assert not player.getProperty("lm.queue.at")


def test_clear_waiting_queue_keeps_radio(music_area):
    area, player = music_area
    player.radio = True
    area.music_wait()
    area.queue_clear()
    assert player.radio and player.audio
    assert not player.files and not area.session_file().exists()


def test_move_with_unchanged_playing_song_persists_queue(music_area):
    area, player = music_area
    original = player.files.copy()
    area.COMMANDS.get("queue_move", lambda *_: None)("1")
    assert player.files[15:17] == original[15:17][::-1]
    assert saved(area) == (player.files, player.at, 0)


def test_radio_play_next_persists_waiting_queue(music_area):
    area, player = music_area
    player.radio = True
    area.music_wait()
    area.enqueue([{"file": "/fixtures/Music/New.flac"}], True)
    assert player.files[13] == "/fixtures/Music/New.flac"
    assert saved(area) == (player.files, 12, 0)
