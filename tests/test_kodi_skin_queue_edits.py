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
    for submodule in ("area_library", "wrap"):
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


@pytest.mark.parametrize("path,roots,chain", [
    ("/music/Rock/Album/", ["/music/"], ["/music/", "/music/Rock/", "/music/Rock/Album/"]),
    ("/music/Rock/Album", ["/radio", "/music"], ["/music/", "/music/Rock/", "/music/Rock/Album/"]),
    ("/music/", ["/music/"], ["/music/"]),
    ("/elsewhere/Album/", ["/music/"], []),
])
def test_folder_chain_runs_from_the_music_root_down(music_area, path, roots, chain):
    area, _ = music_area
    assert area.music.folder_chain(path, roots) == chain


def test_restored_folder_keeps_its_parents_so_back_climbs(music_area, monkeypatch):
    area, _ = music_area
    builtins = []
    shown = {"path": ""}

    def builtin(action, *_):
        builtins.append(action)
        if action.startswith(("ActivateWindow(Music", "Container.Update")):
            shown["path"] = action.split('"')[1]

    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: "/music/Rock/Album/"))
    monkeypatch.setattr(area, "tell", lambda **values: None)
    monkeypatch.setattr(area, "music_roots", lambda: ["/music/"])
    monkeypatch.setattr(area, "label", lambda name: shown["path"] if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: True)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    area.restore("music")
    assert builtins == [f'ActivateWindow(Music,"{area.music.ALBUMS}",return)', 'Container.Update("/music/")',
                        'Container.Update("/music/Rock/")', 'Container.Update("/music/Rock/Album/")']


@pytest.mark.parametrize("owner,path", [("radio", "/radio/Nightride/"), ("music", "plugin://script.lexmedia/albums?group=artists")])
def test_station_and_plugin_pages_restore_as_before(music_area, monkeypatch, owner, path):
    area, _ = music_area
    builtins = []
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: path))
    monkeypatch.setattr(area, "tell", lambda **values: None)
    monkeypatch.setattr(area, "music_roots", lambda: ["/radio/", "/music/"])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda action, *_: builtins.append(action))
    area.restore(owner)
    assert builtins == [f'ActivateWindow(Music,"{path}",return)']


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


def test_folder_refresh_scans_and_refreshes_the_list_at_once(music_area, monkeypatch):
    area, _ = music_area
    calls = []
    labels = {"Container.FolderPath": area.music.ALBUMS, "Skin.String(music_root)": "/my/music"}
    monkeypatch.setattr(area, "label", lambda name: labels[name])
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)) or "OK")
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: calls.append((command, {})))
    area.refresh()
    assert calls == [("AudioLibrary.Scan", {"directory": "/my/music/", "showdialogs": False}), ("Container.Refresh", {})]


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


def test_library_songs_come_in_blocks_with_their_album_cover(music_area, monkeypatch):
    area, _ = music_area
    asked = []
    songs = [{"songid": n, "file": f"http://server/Audio/{n}", "albumid": n % 2, "title": f"Song {n}"} for n in range(7)]

    def call(method, params):
        asked.append((method, dict(params)))
        if method == "AudioLibrary.GetSongs":
            start, end = params["limits"]["start"], params["limits"]["end"]
            return {"songs": songs[start:end], "limits": {"start": start, "end": min(end, len(songs)), "total": len(songs)}}
        if params["properties"] == ["artist"]:
            return {"albums": [{"albumid": 1, "artist": ["Band"]}]}
        return {"albums": [{"albumid": 1, "displayartist": "Band", "thumbnail": "cover.jpg"}]}

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "music_scope", lambda: (("/fixtures/Music/",), ()))
    monkeypatch.setattr(area.tag_music, "BLOCK", 3)
    found = area.tagged_songs({"group": "tracks"})
    assert [params["limits"] for method, params in asked if method == "AudioLibrary.GetSongs"] == [{"start": 0, "end": 3}, {"start": 3, "end": 6}, {"start": 6, "end": 9}]
    assert [method for method, _ in asked].count("AudioLibrary.GetAlbums") == 2
    assert len(found) == 7
    assert [(song["thumbnail"], song["albumartist"]) for song in found if song["albumid"] == 1] == [("cover.jpg", ["Band"])] * 3
    assert {song["thumbnail"] for song in found if song["albumid"] == 0} == {""}


class Card:
    def __init__(self, label, label2="", path=""):
        self.label, self.path, self.properties, self.art = label, path, {}, {}

    def setArt(self, art):
        self.art.update(art)

    def setProperty(self, name, value):
        self.properties[name] = value


def test_overview_shows_a_page_of_cards_with_their_pictures_and_load_more(music_area, monkeypatch):
    area, _ = music_area
    songs = [{"songid": n, "file": f"http://server/Audio/{n:05}", "albumid": n, "artistid": [n // 2 + 1], "artist": [f"Artist {n // 2:04}"], "title": f"Song {n}"}
             for n in range(2402)]
    asked = []
    monkeypatch.setattr(area, "tagged_songs", lambda options, pictures=True: asked.append(("songs", pictures)) or [song | {"thumbnail": ""} for song in songs])
    monkeypatch.setattr(area, "own_pictures", lambda songids: asked.append(("pictures", len(songids))) or {songid: f"{songid}.jpg" for songid in songids})
    monkeypatch.setattr(area.xbmcgui, "ListItem", Card, raising=False)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda face, text, *rest: ([text], 0), raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more"})
    monkeypatch.setattr(area.music, "counted", lambda number, words, key: f"{number} tracks")
    rows = area.tagged_grid({"group": "artists"})
    assert len(rows) == area.tag_music.PAGE + 1
    assert rows[0][1].label == "Artist 0000" and rows[0][1].art["thumb"] == "0.jpg" and rows[0][1].properties["subtitle"] == "2 tracks"
    assert rows[-1][1].properties["more"] == "true" and "tag_path" not in rows[-1][1].properties
    assert area.tag_music.options(rows[-1][0]) == {"group": "artists", "page": "2"}
    assert asked == [("songs", False), ("pictures", area.tag_music.PAGE)]
    last = area.tagged_grid({"group": "artists", "page": "3"})
    assert [row[1].label for row in last][0] == "Artist 1000" and len(last) == 201 and "more" not in last[-1][1].properties


class Tags:
    def __getattr__(self, name):
        return lambda *args: None


class Row(Card):
    def getMusicInfoTag(self):
        return Tags()


def test_track_list_shows_a_page_counts_the_whole_list_and_loads_more(music_area, monkeypatch):
    area, _ = music_area
    songs = [{"songid": n, "file": f"http://server/Audio/{n:05}", "albumid": 1, "title": f"Song {n:05}", "duration": 10, "thumbnail": "album.jpg"} for n in range(1, 1203)]
    monkeypatch.setattr(area, "tagged_songs", lambda options, pictures=True: songs)
    monkeypatch.setattr(area, "own_pictures", lambda songids: {songid: "" if songid % 2 else f"{songid}.jpg" for songid in songids})
    monkeypatch.setattr(area.xbmcgui, "ListItem", Row, raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more"})
    rows = area.tagged_tracks({"group": "tracks"})
    assert len(rows) == area.tag_music.PAGE + 1
    assert [row[1].art["thumb"] for row in rows[:2]] == ["album.jpg", "2.jpg"]
    assert rows[0][1].properties["total"] == "1202" and rows[0][1].properties["seconds"] == "12020"
    assert rows[-1][2] is True and rows[-1][1].properties["more"] == "true" and area.tag_music.options(rows[-1][0])["page"] == "2"
    last = area.tagged_tracks({"group": "tracks", "page": "3"})
    assert len(last) == 202 and last[0][1].label == "Song 01001" and last[-1][2] is False


@pytest.mark.parametrize("button,path,tag_path", [
    ("50", "plugin://script.lexmedia/albums", ""),
    ("51", "/fixtures/Music/Classic Rock/", ""),
    ("51", "plugin://script.lexmedia/tagtracks?group=tracks", ""),
])
def test_music_ok_posts_select_without_waiting_for_kodi(music_area, monkeypatch, button, path, tag_path):
    """A folder Kodi cannot open (a dead network source) sends Kodi back to the album list, which needs Python to load. A call
    that waits for Select would keep Python's lock and hang Kodi behind the busy dialog."""
    area, _ = music_area
    labels = {"System.CurrentControlID": button, "Container.FolderPath": path, "Container(50).ListItem.Property(tag_path)": tag_path,
              "Container(51).ListItem.FileNameAndPath": "/elsewhere/song.flac"}
    builtins = []
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *wait: builtins.append((command, *wait)))
    monkeypatch.setattr(area, "tagged_selection", lambda *_: False)
    monkeypatch.setattr(area, "remember_source", lambda *_: None)
    area.select_row()
    assert builtins == [("Action(Select)",)]


@pytest.mark.parametrize("source,shown_after,warned", [
    ("http://127.0.0.1:57342/", "plugin://script.lexmedia/albums", True),
    ("http://127.0.0.1:57342/", "http://127.0.0.1:57342/", False),
    ("/fixtures/Music/", "plugin://script.lexmedia/albums", False),
])
def test_network_source_that_does_not_open_shows_kodi_error_once(music_area, monkeypatch, source, shown_after, warned):
    """Kodi lists the albums again when a source cannot be opened: the window still shows them. Back from a source that opened
    lists them too, but from the source's folder."""
    area, player = music_area
    labels = {"System.CurrentControlID": "50", "Container.FolderPath": area.music.ALBUMS, "Container(50).ListItem.FolderPath": source,
              "$LOCALIZE[257]": "Error", "$LOCALIZE[15301]": "Couldn't connect to network server"}
    notes = []
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *_: None)
    monkeypatch.setattr(area, "xbmcgui", SimpleNamespace(NOTIFICATION_ERROR="error", Dialog=lambda: SimpleNamespace(notification=lambda *args: notes.append(args))))
    monkeypatch.setattr(area, "music_roots", lambda: ())
    monkeypatch.setattr(area, "wrap", SimpleNamespace(faces=lambda: {"Regular": None}))
    area.select_row()
    labels["Container.FolderPath"] = shown_after
    area.albums_page({})
    area.albums_page({})
    assert notes == ([("Error", "Couldn't connect to network server", "error", 5000)] if warned else [])
    assert player.getProperty("lm.opening") == ""


def test_leaving_music_forgets_the_source_being_opened():
    """Leaving Music from inside a network folder must not leave lm.opening behind for a later albums load to warn about."""
    window = (Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/windows/MyMusicNav.xml").read_text()
    assert "<onunload>ClearProperty(lm.opening,home)</onunload>" in window
