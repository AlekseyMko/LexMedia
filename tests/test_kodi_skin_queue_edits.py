import importlib
import json
import sys
import threading
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"


class Song(str):
    """A song of the queue, with what a script has written on it."""

    def __new__(cls, file):
        song = super().__new__(cls, file)
        song.written = {}
        return song

    def getPath(self):
        return str(self)

    def getProperty(self, name):
        return self.written.get(name, "")

    def setProperty(self, name, value):
        self.written[name] = value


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
                "Player.FilenameAndPath": "pvr://station" if self.radio else self.files[self.at] if self.audio and self.files else "",
                "MusicPlayer.PlaylistPosition": str(self.at + 1) if self.audio and not self.radio else "",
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
            limits = params.get("limits", {})
            return {"items": [{"file": file} for file in self.files[limits.get("start", 0):limits.get("end")]], "limits": {"total": len(self.files)}}
        if method == "Playlist.GetProperties":
            return {"size": len(self.files)}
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
            self.at = {a: b, b: a}.get(self.at, self.at)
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

    def play_list(self, _):
        """Kodi's queue as its Python shows it: a song that is asked for is the one in the queue and no copy."""
        def song(_, place):
            self.files[place] = self.files[place] if isinstance(self.files[place], Song) else Song(self.files[place])
            return self.files[place]

        def add(_, path, item, place):
            self.files.insert(place if place >= 0 else len(self.files), item if isinstance(item, Song) else path)

        return type("PlayList", (), {"__getitem__": song, "add": add, "size": lambda _: len(self.files)})()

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
    kodi = SimpleNamespace(call=player.call, home=lambda: player, spoken=lambda: "en", wait_for=lambda check, steps=1: check(), sheet_gone=lambda: True, name_labels=list, menu_walks=lambda: False)
    kodi.call_each = lambda method, many: [kodi.call(method, params) for params in many]
    kodi.run = kodi.open_window = lambda command, steps=1: sys.modules["xbmc"].executebuiltin(command)
    monkeypatch.setitem(sys.modules, f"{package.__name__}.kodi", kodi)
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(getInfoLabel=player.label, getCondVisibility=player.visible, executebuiltin=player.builtin, PLAYLIST_MUSIC=0, PlayList=player.play_list,
                                                                    Monitor=lambda: SimpleNamespace(abortRequested=lambda: False)))
    monkeypatch.setitem(sys.modules, "xbmcgui", ModuleType("xbmcgui"))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda _: str(tmp_path), exists=lambda _: False))
    area =importlib.import_module(f"{package.__name__}.area_music")
    player.helper_put = area.put
    monkeypatch.setattr(area, "put", player.put)
    area.keep()
    yield area, player
    for name in list(sys.modules):
        if name.startswith(package.__name__ + "."):
            sys.modules.pop(name)


def saved(area):
    place = area.place_file().read_text() if area.place_file().exists() else ""
    return area.playback.restored(area.session_file().read_text(), place)[:3]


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
    folder = files[0].rpartition("/")[0] + "/"
    assert queries == [{"properties": ["file"], "filter": {"field": "path", "operator": "is", "value": [folder]}, "limits": {"start": 0, "end": 5000}}]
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
    assert batches == [ids[:37], ids[37:87], ids[87:]]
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


BUSY, IN_MUSIC, SCANS = "Window.IsActive(busydialog)", "Window.IsActive(music)", "Library.IsScanningMusic"


@pytest.fixture
def scanned_music(music_area, monkeypatch, tmp_path):
    """`steps`: what holds after each wait, the last of them from then on. `done`: the scans and what Kodi is asked for, with the number of waits before it."""
    area, _ = music_area
    state = SimpleNamespace(area=area, done=[], steps=[{IN_MUSIC}], waits=0, slept=0, ends_at=None, roots=(), starts="OK", at_a_wait=lambda: None)
    ended = lambda: state.ends_at is not None and state.waits >= state.ends_at
    held = lambda: (tmp_path / "lexmedia-music-scan").exists()

    def wait(seconds=0):
        state.waits += 1
        state.slept += seconds
        state.at_a_wait()
        if len(state.steps) > 1:
            state.steps.pop(0)
        return ended()

    def call(method, params):
        assert held(), "a scan can be over before Kodi has told of its start"
        state.done.append((params.get("directory"), state.waits))
        if state.starts == "OK":
            area.scan_begun()
        return state.starts

    monkeypatch.setattr(area, "label", lambda name: "/my/music" if name == "Skin.String(music_root)" else "")
    monkeypatch.setattr(area.library_folders, "selected", lambda name: state.roots)
    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "wait_for", lambda ready, steps=80: any(ready() or wait() for _ in range(steps)))
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=wait, abortRequested=ended))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in state.steps[0])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: state.done.append((command, state.waits)))

    def scan_ends():
        area.scan_begun()
        area.scan_ended()
        return area.music_scanned()

    state.scan_ends, state.held, state.next = scan_ends, held, lambda: area.kodi.home().getProperty("lm.music.scan.next")
    return state


@pytest.mark.parametrize("already", [False, True])
def test_music_refresh_asks_for_a_scan_and_not_for_the_list(scanned_music, already):
    """Kodi loads the open list itself at the end of every scan."""
    if already:
        scanned_music.steps = [{IN_MUSIC, SCANS}]
    scanned_music.area.refresh()
    assert scanned_music.done == ([] if already else [("/my/music/", 0)])
    scanned_music.steps = [{IN_MUSIC}]
    assert not scanned_music.scan_ends() and len(scanned_music.done) == (not already) and not scanned_music.held()


@pytest.mark.parametrize("roots", [(), ("/gone/", "/away/")])
def test_music_refresh_without_a_scan_loads_the_list_at_once(scanned_music, roots):
    scanned_music.roots, scanned_music.starts = roots, {}
    scanned_music.area.refresh()
    assert scanned_music.done[-1] == ("Container.Refresh", 0) and not scanned_music.held()


def test_the_next_chosen_folder_waits_until_the_open_list_is_loaded_anew(scanned_music):
    """A scan that ends meanwhile has the list loaded once more within that."""
    scanned_music.roots = ("/first/", "/second/")
    scanned_music.area.refresh()
    scanned_music.steps = [{IN_MUSIC}, {IN_MUSIC, BUSY}, {IN_MUSIC, BUSY}, {IN_MUSIC}, {IN_MUSIC, BUSY}, {IN_MUSIC}]
    scanned_music.area.same_list.tell("old")
    assert scanned_music.scan_ends() and scanned_music.done == [("/first/", 0), ("Container.Refresh", 3), ("/second/", 5)] and scanned_music.held()
    assert not scanned_music.scan_ends() and len(scanned_music.done) == 3 and not scanned_music.held() and not scanned_music.next()


def test_a_list_that_is_not_of_the_helper_is_not_loaded_again(scanned_music):
    scanned_music.roots = ("/first/", "/second/")
    scanned_music.area.refresh()
    assert scanned_music.scan_ends() and [what for what, _ in scanned_music.done] == ["/first/", "/second/"]


def test_the_next_chosen_folder_waits_until_kodi_has_put_the_last_scan_away(scanned_music):
    """Kodi tells of the end first, and a scan asked for before that only stops the old one."""
    scanned_music.roots = ("/first/", "/second/")
    scanned_music.area.refresh()
    scanned_music.steps = [{SCANS}, {SCANS}, set()]
    assert scanned_music.scan_ends() and scanned_music.done[-1] == ("/second/", 3), "and half a second for the loads of its end"


def test_the_next_chosen_folder_does_not_wait_for_ever(scanned_music):
    """While Kodi draws nothing, its conditions stay what they were."""
    scanned_music.roots, scanned_music.steps = ("/first/", "/second/"), [{IN_MUSIC, BUSY, SCANS}]
    scanned_music.area.scan_selected_music(scanned_music.roots, 0)
    assert scanned_music.scan_ends() and scanned_music.done[-1][0] == "/second/" and scanned_music.waits > 400, "but a large list may take ten seconds"


@pytest.mark.parametrize("meanwhile", ["pressed again", "somebody else"])
def test_what_began_while_the_list_was_loaded_is_left_alone(scanned_music, meanwhile):
    scanned_music.roots = ("/first/", "/second/", "/third/")
    scanned_music.area.refresh()
    before = scanned_music.next()

    def begins():
        if SCANS not in scanned_music.steps[0]:
            (scanned_music.area.refresh if meanwhile == "pressed again" else scanned_music.area.scan_begun)()
            scanned_music.steps = [{IN_MUSIC, SCANS}]

    scanned_music.at_a_wait = begins
    assert scanned_music.scan_ends() and {what for what, _ in scanned_music.done} == {"/first/"} and scanned_music.held()
    assert (scanned_music.next() != before) is (meanwhile == "pressed again"), "its end goes on"


@pytest.mark.parametrize("ends_at", [1, 2])
def test_no_next_folder_is_scanned_when_kodi_ends(scanned_music, ends_at):
    scanned_music.roots, scanned_music.ends_at = ("/first/", "/second/"), ends_at
    scanned_music.area.refresh()
    scanned_music.steps = [{IN_MUSIC, BUSY}]
    assert scanned_music.scan_ends() and scanned_music.done == [("/first/", 0)], "and Home does nothing more either"


def test_a_list_that_shows_what_was_is_loaded_once_more_when_kodi_has_done_with_it(scanned_music):
    """Two lists can ask, and the end of the scan is told besides."""
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell("old")
    scanned_music.steps = [{IN_MUSIC}, {IN_MUSIC, BUSY}, {IN_MUSIC, BUSY}, {IN_MUSIC}]
    for _ in range(2):
        scanned_music.area.COMMANDS["music_load_anew"]("")
    assert scanned_music.done == [("Container.Refresh", 3)] and not scanned_music.held() and scanned_music.waits == 4, "and nothing is asked before that load is over"


@pytest.mark.parametrize("listed", ["old", ""])
def test_the_file_stays_until_kodi_has_loaded_its_list_for_the_end(scanned_music, listed):
    """Kodi tells of the end before it asks for those loads, and its condition changes last."""
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell(listed)
    answers, there = [True, False], []
    scanned_music.area.same_list.scan_runs = lambda: answers.pop(0) if answers else False
    scanned_music.at_a_wait = lambda: there.append(scanned_music.held())
    scanned_music.area.load_anew()
    assert there and there[0] and scanned_music.slept >= .5 and not scanned_music.held()
    assert [what for what, _ in scanned_music.done] == (["Container.Refresh"] if listed else [])


def test_the_file_goes_with_the_scan_when_no_list_is_open(scanned_music):
    """Else the next list, whenever it is opened, would be taken for one that was made too soon."""
    scanned_music.area.scan_begun()
    scanned_music.steps = [{SCANS}, {SCANS}, set()]
    assert not scanned_music.scan_ends() and not scanned_music.held()


def test_refresh_pressed_while_a_list_waits_for_its_rows_forgets_nothing(scanned_music):
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell("old")
    scanned_music.area.refresh()
    scanned_music.area.load_anew()
    assert [what for what, _ in scanned_music.done] == ["/my/music/", "Container.Refresh"]


def test_two_that_ask_wait_for_each_other(scanned_music):
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell("old")
    other = threading.Thread(target=scanned_music.area.load_anew)
    with scanned_music.area.LOADS:
        other.start()
        other.join(.05)
        assert other.is_alive() and not scanned_music.done
    other.join(5)
    assert len(scanned_music.done) == 1


def test_a_list_opened_again_during_a_scan_is_loaded_once_more_at_once(scanned_music):
    """The viewer may have chosen another order."""
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell("old")
    scanned_music.steps = [{IN_MUSIC, SCANS}]
    scanned_music.area.COMMANDS["music_load_anew"]("")
    assert scanned_music.done == [("Container.Refresh", 0)] and scanned_music.area.same_list.told() == "fresh"


@pytest.mark.parametrize("runs", [False, True])
def test_a_list_that_was_left_is_not_loaded(scanned_music, runs):
    """It is made when the viewer comes back."""
    scanned_music.area.scan_begun()
    scanned_music.area.same_list.tell("old")
    scanned_music.steps = [{SCANS} if runs else set()]
    scanned_music.area.COMMANDS["music_load_anew"]("")
    assert not scanned_music.done and scanned_music.area.same_list.told() == ("fresh" if runs else None)


@pytest.mark.parametrize("runs", [False, True])
def test_a_scan_of_before_the_service_is_known(scanned_music, runs):
    """Kodi begins the scan of its start before it starts the service, which hears of its end alone."""
    scanned_music.steps = [{IN_MUSIC, SCANS} if runs else {IN_MUSIC}]
    scanned_music.area.scan_begun()
    scanned_music.area.kodi.home().setProperty("lm.music.scan.next", "key:1")
    scanned_music.area.scan_of_before()
    assert scanned_music.held() is runs and not scanned_music.next()


def test_folders_chosen_anew_end_the_chain(scanned_music):
    scanned_music.roots = ("/first/", "/second/")
    scanned_music.area.refresh()
    scanned_music.roots = ("/first/", "/new/")
    assert not scanned_music.scan_ends() and scanned_music.done == [("/first/", 0)] and not scanned_music.next() and not scanned_music.held()


def test_scans_are_forgotten(scanned_music):
    scanned_music.area.scan_begun()
    scanned_music.area.kodi.home().setProperty("lm.music.scan.next", "key:1")
    scanned_music.area.forget_scans()
    assert not scanned_music.held() and not scanned_music.next()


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
    """A list that Kodi cannot cut into pages itself; test_large_music_lists has the others."""
    area, _ = music_area
    monkeypatch.setattr(area, "library_question", lambda options: None)
    monkeypatch.setattr(area.kodi, "call", lambda method, params: {})
    songs = [{"songid": n, "file": f"http://server/Audio/{n:05}", "albumid": n, "artistid": [n // 2 + 1], "artist": [f"Artist {n // 2:04}"], "title": f"Song {n}"}
             for n in range(2402)]
    asked = []
    monkeypatch.setattr(area, "tagged_songs", lambda options, pictures=True: asked.append(("songs", pictures)) or [{**song, "thumbnail": ""} for song in songs])
    monkeypatch.setattr(area, "own_pictures", lambda songids: asked.append(("pictures", len(songids))) or {songid: f"{songid}.jpg" for songid in songids})
    monkeypatch.setattr(area.xbmcgui, "ListItem", Card, raising=False)
    monkeypatch.setattr(area.wrap, "faces", lambda: {"Regular": None}, raising=False)
    monkeypatch.setattr(area.wrap, "cut", lambda face, text, *rest: ([text], 0), raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back"})
    monkeypatch.setattr(area.music, "counted", lambda number, words, key: f"{number} tracks")
    monkeypatch.setattr(area, "label", lambda name: area.tag_music.address("artists") if name == "Container.FolderPath" else "")
    rows = area.tagged_grid({"group": "artists"})
    assert len(rows) == area.tag_music.PAGE + 1
    assert rows[0][1].label == "Artist 0000" and rows[0][1].art["thumb"] == "0.jpg" and rows[0][1].properties["subtitle"] == ""
    assert rows[-1][1].properties["more"] == "true" and "tag_path" not in rows[-1][1].properties
    assert rows[-1][0] == area.tag_music.turn_address(2) and rows[-1][2] is True
    assert asked == [("songs", False), ("pictures", area.tag_music.PAGE)]
    area.tell(music_pages=json.dumps({area.tag_music.list_key({"group": "artists"}): 3}))
    last = area.tagged_grid({"group": "artists"})
    assert [row[1].label for row in last][:2] == ["Back", "Artist 1000"] and len(last) == 202 and "more" not in last[-1][1].properties
    assert last[0][0] == area.tag_music.turn_address(3) and last[0][2] is True
    assert (last[0][1].properties["more"], last[0][1].properties["back"]) == ("true", "3")
    assert "tag_path" not in last[0][1].properties and "lm_folder" not in last[0][1].properties


class Tags:
    def __getattr__(self, name):
        return lambda *args: None


class Row(Card):
    def getMusicInfoTag(self):
        return Tags()


def test_track_list_shows_a_page_counts_the_whole_list_and_loads_more(music_area, monkeypatch):
    area, _ = music_area
    monkeypatch.setattr(area, "library_question", lambda options: None)
    songs = [{"songid": n, "file": f"http://server/Audio/{n:05}", "albumid": 1, "title": f"Song {n:05}", "duration": 10, "thumbnail": "album.jpg"} for n in range(1, 1203)]
    monkeypatch.setattr(area, "tagged_songs", lambda options, pictures=True: songs)
    monkeypatch.setattr(area, "own_pictures", lambda songids: {songid: "" if songid % 2 else f"{songid}.jpg" for songid in songids})
    monkeypatch.setattr(area.xbmcgui, "ListItem", Row, raising=False)
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back"})
    monkeypatch.setattr(area, "label", lambda name: area.tag_music.address("tracks") if name == "Container.FolderPath" else "")
    rows = area.tagged_tracks({"group": "tracks"})
    assert len(rows) == area.tag_music.PAGE + 1
    assert [row[1].art["thumb"] for row in rows[:2]] == ["album.jpg", "2.jpg"]
    assert rows[0][1].properties["total"] == "1202" and rows[0][1].properties["seconds"] == "12020"
    assert rows[-1][2] is True and rows[-1][1].properties["more"] == "true" and rows[-1][0] == area.tag_music.turn_address(2)
    area.tell(music_pages=json.dumps({area.tag_music.list_key({"group": "tracks"}): 2}))
    middle = area.tagged_tracks({"group": "tracks"})
    assert [(row[1].label, row[0]) for row in (middle[0], middle[-1])] == [("Back", area.tag_music.turn_address(2)), ("Load more", area.tag_music.turn_address(3))]
    assert middle[0][2] is True and "total" not in middle[0][1].properties
    assert middle[1][1].label == "Song 00501" and middle[1][1].properties["total"] == "1202" and middle[1][1].properties["seconds"] == "12020"
    area.tell(music_pages=json.dumps({area.tag_music.list_key({"group": "tracks"}): 3}))
    last = area.tagged_tracks({"group": "tracks"})
    assert len(last) == 203 and last[1][1].label == "Song 01001" and last[-1][2] is False


@pytest.fixture
def turning(music_area, monkeypatch):
    """A track list on screen: `show` puts another list or page there."""
    area, player = music_area
    labels, builtins = {}, []

    def show(path, back="", view=51):
        labels.clear()
        labels.update({"Container.FolderPath": path, f"Container({view}).ListItemAbsolute(0).Property(back)": back})

    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: builtins.append(command))
    monkeypatch.setattr(area, "wait_for", lambda ready: ready())
    monkeypatch.setattr(area, "say", lambda: {"load_more": "Load more", "back": "Back"})
    show(area.tag_music.address("tracks"))
    return SimpleNamespace(area=area, home=player, show=show, builtins=builtins)


@pytest.mark.parametrize("group,view", [("tracks", 51), ("artists", 50)])
def test_load_more_and_back_change_the_page_under_the_same_address(turning, group, view):
    area, options = turning.area, {"group": group}
    path = area.tag_music.address(group)
    turning.show(path, view=view)
    assert area.turn({"before": "2"}) is None
    assert area.page_shown(options) == 2
    assert turning.home.getProperty("lm.music.turned") == "2"
    turning.show(path, "2", view)
    area.turn({"before": "3"})
    assert area.page_shown(options) == 3 and turning.home.getProperty("lm.music.turned") == "3"
    turning.show(path, "3", view)
    area.turn({"before": "3"})
    assert area.page_shown(options) == 2 and turning.home.getProperty("lm.music.turned") == ""
    back, onward = area.turns(2, True, lambda *row: row)
    assert onward[0][1] == area.tag_music.turn_address(3), "Kodi selects the entry that was pressed"
    assert not turning.builtins, "asking for the list or its focus while Kodi fills it crashes Kodi 21.3"
    turning.show(path, "2", view)
    area.turn({"before": "2"})
    assert area.page_shown(options) == 1


def test_a_page_survives_a_visit_to_an_artist_and_starts_anew_from_another_list(turning):
    area, artists = turning.area, {"group": "artists"}
    turning.show(area.tag_music.address("artists"), view=50)
    area.turn({"before": "2"})
    turning.show(area.tag_music.address("albums", artists=6, title="Band"), view=50)
    assert area.page_shown(artists) == 2
    turning.show(area.tag_music.address("genres"), view=50)
    assert area.page_shown(artists) == 1
    turning.show(area.tag_music.address("artists"), view=50)
    assert area.page_shown(artists) == 1


def test_sorting_a_later_page_starts_at_the_first(turning, monkeypatch):
    area = turning.area
    area.turn({"before": "2"})
    turning.builtins.clear()
    monkeypatch.setattr(area, "give_focus", turning.builtins.append)
    area.rearrange(field="date")
    assert area.page_shown({"group": "tracks"}) == 1
    assert turning.builtins == ['Skin.SetString(music_sort,"date,asc")', "SetFocus(51,1,absolute)", "Container.Refresh", area.SORT_CHIPS["date"]]


def test_playing_a_later_page_queues_all_songs_and_neither_entry(turning, monkeypatch):
    area, songs = turning.area, [{"songid": n, "file": f"/music/{n}.mp3", "title": str(n)} for n in range(1, 4)]
    turning.show(area.tag_music.address("tracks"), "2")
    shown = area.label
    extra = {"Container(51).NumItems": "3", "Container(51).ListItemAbsolute(0).Property(more)": "true"}
    monkeypatch.setattr(area, "label", lambda name: extra.get(name) or shown(name))
    monkeypatch.setattr(area, "library_question", lambda options: None)
    monkeypatch.setattr(area, "sorted_tagged", lambda options: songs)
    queued = []
    monkeypatch.setattr(area, "queue_up", lambda files, **how: queued.append((files, how["first"], how["song_ids"])))
    assert area.tagged_selection(3)
    assert queued == [(["/music/1.mp3", "/music/2.mp3", "/music/3.mp3"], 2, [1, 2, 3])]
    assert [song["songid"] for song in area.page_songs()] == [1, 2, 3]


@pytest.mark.parametrize("name", ["tracks", "artists", "albums", "genres", "folders", "playlists"])
def test_a_tab_becomes_the_first_list_of_the_window_so_back_leaves_music(turning, monkeypatch, name):
    area = turning.area
    path = area.tag_music.address(name) if name in area.tag_music.GROUPS else area.music.ALBUMS
    turning.home.setProperty("lm.music.pages", json.dumps({area.tag_music.list_key(area.tag_music.options(path)): 3}))
    turning.show(area.tag_music.address("genres" if name == "tracks" else "tracks"))
    monkeypatch.setattr(area.area_library, "playlists_tab", lambda kind: turning.builtins.append(f"playlists of {kind}"), raising=False)
    monkeypatch.setattr(area, "wait_for", lambda ready: turning.show(path) or ready())
    monkeypatch.setattr(area, "give_focus", turning.builtins.append)
    area.music_tab(name)
    chosen = ["playlists of music", "Skin.SetString(music_tab,playlists)"] if name == "playlists" else ["Skin.Reset(music_tab)"]
    assert turning.builtins == [*chosen, f'ReplaceWindow(Music,"{path}",return)', 512]
    assert turning.home.getProperty("lm.music.tab.chosen") == "1"
    assert area.pages_shown() == {}, "a tab starts at its first page"


def test_the_tab_on_screen_is_not_opened_again(turning, monkeypatch):
    monkeypatch.setattr(turning.area, "give_focus", turning.builtins.append)
    turning.area.music_tab("tracks")
    assert turning.builtins == ["Skin.Reset(music_tab)", 512]
    assert not turning.home.getProperty("lm.music.tab.chosen")


def test_opening_music_at_a_tab_keeps_the_playlists_tab():
    window = (LIB.parents[3] / "src/areas/music/windows/MyMusicNav.xml").read_text(encoding="utf-8")
    assert ('<onload condition="String.IsEmpty(Window(home).Property(lm.return)) + String.IsEmpty(Window(home).Property(lm.music.tab.chosen))">'
            "Skin.Reset(music_tab)</onload>\n\t<onload>ClearProperty(lm.music.tab.chosen,home)</onload>") in window


def test_turning_outside_a_music_list_changes_nothing(turning):
    turning.show("/music/")
    assert turning.area.turn({"before": "2"}) is None
    assert turning.area.pages_shown() == {}


def test_a_list_that_cannot_be_opened_is_reported_to_kodi(monkeypatch):
    ended = []
    plugin = SimpleNamespace(addDirectoryItems=lambda handle, items, size: not items, endOfDirectory=lambda handle, **how: ended.append(how))
    window = SimpleNamespace(getProperty=lambda _: "", setProperty=lambda *_: None)
    for name in ("xbmc", "xbmcgui", "xbmcvfs", "xbmcaddon"):
        monkeypatch.setitem(sys.modules, name, SimpleNamespace(WindowXMLDialog=object, Monitor=object, Player=object, translatePath=lambda _: "/nowhere", Window=lambda _: window))
    monkeypatch.setitem(sys.modules, "xbmcplugin", plugin)
    package = ModuleType("main_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    for area in ("edit", "home", "library", "livetv", "music", "player", "settings", "shared"):
        monkeypatch.setitem(sys.modules, f"main_fixture.area_{area}", SimpleNamespace(PAGES={"turn": lambda options: None} if area == "music" else {}, COMMANDS={}))
    importlib.import_module("main_fixture.main").directory("plugin://script.lexmedia/turn", 1, "?before=2")
    sys.modules.pop("main_fixture.main")
    assert ended == [{"succeeded": False}]


FOLDER = "/fixtures/Music/Sample Folder/"
TAGGED = "plugin://script.lexmedia/tagtracks?albums=7&title=Sample%20Album"


@pytest.fixture
def opened(music_area, monkeypatch):
    """A page that opens after another one: `show` puts songs and folders into its list, `during` runs while the rows are awaited."""
    area, home = music_area
    before = {"path": "/before/", "title": "Before", "artist": "Sample Artist", "facts": "3 tracks", "cover": "before.jpg", "text": "Before", "songs": "1", "station": "Before FM", "covers": "1"}
    for name, value in before.items():
        home.setProperty(f"lm.page.{name}", value)
    labels, files, during = {}, set(), []

    def show(path, songs=()):
        labels.clear()
        labels.update({"Container.FolderPath": path, "Container(51).NumItems": str(len(songs)), "Container.TotalTime": "3:00"})
        for row, song in enumerate(songs):
            labels.update({f"Container(51).ListItemAbsolute({row}).{field}": value for field, value in song.items()})

    def wait_for(ready):
        for act in during:
            act()
        return ready()

    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area, "say", lambda: area.music.texts("en"))
    monkeypatch.setattr(area, "wait_for", wait_for)
    monkeypatch.setattr(area, "give_focus", lambda control: None)
    monkeypatch.setattr(area, "station_roots", lambda: ())
    monkeypatch.setattr(area, "folder_covers", lambda places: {})
    monkeypatch.setattr(area, "covers_stamp", lambda: "")
    monkeypatch.setattr(area.xbmcvfs, "exists", lambda path: path in files, raising=False)
    return SimpleNamespace(area=area, home=home, show=show, labels=labels, files=files, during=during, head=lambda: {name: home.getProperty(f"lm.page.{name}") for name in before})


def song_row(name, cover="", artist="Sample Singer"):
    return {"FileNameAndPath": f"{FOLDER}{name}.mp3", "Title": name, "Artist": artist, "Art(thumb)": cover}


@pytest.mark.parametrize("path,title", [(FOLDER, "Sample Folder"), (TAGGED, "Sample Album")])
def test_an_opened_page_has_its_title_before_its_rows_are_read(opened, path, title):
    opened.show(path)
    seen = []
    opened.during.append(lambda: seen.append(opened.head()))
    opened.area.page()
    assert seen == [{"path": path, "title": title, "artist": "", "facts": "", "cover": "", "text": "", "songs": "", "station": "", "covers": ""}]


@pytest.mark.parametrize("path,moment", [(TAGGED, "wait_for"), (FOLDER, "station_roots"), (FOLDER, "wait_for"), (FOLDER, "page_album"), (FOLDER, "listed_songs"), (FOLDER, "exists")])
def test_a_late_answer_for_a_page_that_was_left_changes_nothing(opened, monkeypatch, path, moment):
    opened.home.setProperty("lm.station.open", path)
    opened.show(path, [song_row("One")])
    new_head = dict.fromkeys(opened.head(), "new")

    def leave():
        opened.show("/fixtures/Music/Next/", [song_row("Two")])
        for name in new_head:
            opened.home.setProperty(f"lm.page.{name}", "new")

    if moment == "wait_for":
        opened.during.append(leave)
    else:
        owner = opened.area.xbmcvfs if moment == "exists" else opened.area
        answer = getattr(owner, moment)
        monkeypatch.setattr(owner, moment, lambda *args: (answer(*args), leave())[0])
    opened.area.page()
    assert opened.head() == new_head


NEXT = "/fixtures/Music/Next/"


class PageTimer:
    """The skin timer lm_page as Kodi 21 runs it: twice a second it is started or stopped, and only its start asks for a head."""

    def __init__(self, opened, monkeypatch):
        self.opened, self.running, self.heads = opened, False, 0
        monkeypatch.setattr(opened.area.xbmc, "executebuiltin", self.builtin)

    def builtin(self, command, *_):
        assert command == "Skin.TimerStop(lm_page)"
        self.running = False

    def look(self):
        folder = self.opened.labels["Container.FolderPath"]
        missing = folder != self.opened.head()["path"]
        if missing and not self.running:
            self.running, self.heads = True, self.heads + 1
            self.opened.home.setProperty("lm.page.asked", folder)
            self.opened.area.page()
        elif not missing:
            self.running = False


@pytest.mark.parametrize("path,title", [(FOLDER, "Sample Folder"), (TAGGED, "Sample Album")])
@pytest.mark.parametrize("moment", ["while the head is written", "before Kodi looks again"])
def test_a_folder_opened_right_after_another_one_gets_its_own_head(opened, monkeypatch, path, title, moment):
    timer = PageTimer(opened, monkeypatch)
    follow = lambda: opened.show(NEXT, [song_row("Two")])
    opened.show(path, [song_row("One")])
    if moment == "while the head is written":
        opened.during.append(follow)
    timer.look()
    opened.during.clear()
    follow()
    timer.look()
    assert (opened.head()["path"], opened.head()["title"]) == (NEXT, "Next")
    for _ in range(3):
        timer.look()
    assert timer.heads == 2


def test_the_head_of_a_folder_that_stays_open_is_written_once(opened, monkeypatch):
    timer = PageTimer(opened, monkeypatch)
    opened.show(FOLDER, [song_row("One")])
    for _ in range(4):
        timer.look()
    assert opened.head()["path"] == FOLDER and timer.heads == 1


@pytest.mark.parametrize("path,asked,focus", [
    (FOLDER, FOLDER, []), (TAGGED, TAGGED, []),
    (FOLDER, "/fixtures/Music/", [601]), (TAGGED, "/fixtures/Music/", [601]), ("plugin://script.lexmedia/tagtracks?group=tracks", FOLDER, [512])])
def test_a_folder_that_the_timer_was_not_started_for_takes_the_focus_itself(opened, monkeypatch, path, asked, focus):
    """The timer gives the focus to Play for the folder it sees. Another one can be open by the time the helper is asked."""
    given = []
    monkeypatch.setattr(opened.area.xbmc, "executebuiltin", lambda command, *_: given.append(command))
    opened.home.setProperty("lm.page.asked", asked)
    opened.show(path, [song_row("One")])
    opened.area.page()
    assert given == [*(f"SetFocus({control})" for control in focus), "Skin.TimerStop(lm_page)"]


@pytest.mark.parametrize("covers,found,files,shown", [
    (["", "own.jpg"], "front.png", ["folder.jpg"], "front.png"),
    (["", "own.jpg"], "", ["folder.jpg"], f"{FOLDER}folder.jpg"),
    ([], "", ["folder.jpg"], f"{FOLDER}folder.jpg"),
    ([""], "", [], ""),
])
def test_a_page_shows_the_picture_of_its_folder(opened, covers, found, files, shown):
    """`found` is the one Kodi has for the folder."""
    opened.show(FOLDER, [song_row(f"Song {number}", cover) for number, cover in enumerate(covers)])
    opened.labels["Container.Art(thumb)"] = found
    opened.files.update(FOLDER + name for name in files)
    opened.area.page()
    assert opened.head()["cover"] == shown
    assert opened.head()["artist"] == ("Sample Singer" if covers else "")


@pytest.mark.parametrize("logo,found,shown", [("logo.png", "folder.jpg", "logo.png"), ("", "folder.jpg", "folder.jpg"), ("", "", "own.jpg")])
def test_a_station_without_a_logo_has_the_picture_of_its_folder_or_of_a_song(opened, monkeypatch, logo, found, shown):
    monkeypatch.setattr(opened.area.music, "station_of", lambda *args: "Sample FM")
    monkeypatch.setattr(opened.area, "channel", lambda name: {"thumbnail": logo})
    opened.home.setProperty("lm.station.open", FOLDER)
    opened.show(FOLDER, [{**song_row("One"), "Album": "A"}, {**song_row("Two", "own.jpg"), "Album": "B"}])
    opened.labels["Container.Art(thumb)"] = found
    opened.area.page()
    assert opened.head()["cover"] == shown


def test_the_pictures_of_the_rows_are_named_together_before_the_cover_is_looked_for(opened, monkeypatch):  # see kodi.name_labels
    named = set()
    opened.show(FOLDER, [song_row("One"), song_row("Two", "own.jpg")])
    monkeypatch.setattr(opened.area, "page_album", lambda: (True, False))
    monkeypatch.setattr(opened.area, "listed_songs", lambda: [{"artist": "A", "album": "A", "cover": ""}])
    monkeypatch.setattr(opened.area.kodi, "name_labels", named.update)
    opened.area.page()
    assert opened.head()["cover"] == "own.jpg"
    assert {f"Container({opened.area.ROWS}).ListItemAbsolute({row}).Art(thumb)" for row in (0, 1)} <= named


def test_the_late_cover_of_an_album_that_was_left_changes_nothing(opened):
    opened.show(FOLDER, [{**song_row("One", "own.jpg"), "Album": "A"}])
    new_head = dict.fromkeys(opened.head(), "new")

    def leave():
        if opened.head()["facts"]:
            opened.show("/fixtures/Music/Next/", [song_row("Two", "next.jpg")])
            for name in new_head:
                opened.home.setProperty(f"lm.page.{name}", "new")

    opened.during.append(leave)
    opened.area.page()
    assert opened.head() == new_head


class SongItem:
    """A list item as Kodi keeps it: the music tag exists only once it was asked for."""

    def __init__(self, label="", path=""):
        self.label, self.path, self.tagged = label, path, False

    def getLabel(self):
        return self.label

    def getPath(self):
        return self.path

    def getMusicInfoTag(self):
        self.tagged = True
        return SimpleNamespace(getDbId=lambda: self.dbid)


@pytest.mark.parametrize("path,file,dbid,own", [
    ("musicdb://songs/7.flac", "/fixtures/Music/Jazz/007.flac", 7, True),
    ("/fixtures/Radio/Sample FM/007.mp3", "/fixtures/Radio/Sample FM/007.mp3", -1, False),
    ("plugin://plugin.audio.sample/7", "http://127.0.0.1/7.mp3", -1, True),
])
@pytest.mark.parametrize("ended", ["", "getPlayingItem", "getPlayingFile"])
def test_track_information_opens_kodis_dialog_for_the_playing_song(music_area, monkeypatch, path, file, dbid, own, ended):
    """Kodi shows nothing for a song without a music tag, such as one outside the library. One of the library stays as it is: the tracks of
    an album in one file differ in their number alone."""
    area, player = music_area
    playing = SongItem("Sample Song", path)
    playing.dbid = dbid
    shown, builtins = [], []

    def answer(name, value):
        def asked():
            if name == ended:
                raise RuntimeError("Kodi is not playing any file")
            return value
        return asked

    label = player.label
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: "info" if name.endswith("Property(choice)") else label(name))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: builtins.append(command))
    monkeypatch.setattr(area.xbmc, "Player", lambda: SimpleNamespace(getPlayingItem=answer("getPlayingItem", playing),
                                                                      getPlayingFile=answer("getPlayingFile", file)), raising=False)
    monkeypatch.setattr(area.xbmcgui, "ListItem", SongItem, raising=False)
    monkeypatch.setattr(area.xbmcgui, "Dialog", lambda: SimpleNamespace(info=shown.append), raising=False)
    area.pick()
    if ended == "getPlayingItem" or ended and not own:
        assert shown == []
    elif own:
        assert shown == [playing]
    else:
        (song,) = shown
        assert song is not playing
        assert (song.getLabel(), song.getPath(), song.tagged) == ("Sample Song", file, True)
    assert builtins == ["Dialog.Close(1152)"]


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


@pytest.fixture
def crossed(music_area, monkeypatch):
    """The queue with the focus on the cross of a row. Kodi goes back to the first row when the list is read anew."""
    area, player = music_area
    player.focus = "813"
    call, label, builtin, visible = player.call, player.label, player.builtin, player.visible

    def removing(method, params):
        answer = call(method, params)
        if method in {"Playlist.Remove", "Playlist.Clear"}:
            player.row = 0
        return answer

    def labelled(name):
        return {"Container(50).NumItems": str(len(player.files)), "System.CurrentControlID": player.focus}.get(name) or label(name)

    def built(command, wait=False):
        if command.startswith("Control.Move(50,"):
            player.row += int(command.rstrip(")").partition(",")[2])
        elif command.startswith("SetFocus("):
            player.focus = command[len("SetFocus("):-1]
        else:
            builtin(command, wait)

    stays = "PVR.IsPlayingRadio | !String.IsEmpty(Window(home).Property(lm.last))"
    monkeypatch.setattr(area.kodi, "call", removing)
    monkeypatch.setattr(area, "label", labelled)
    monkeypatch.setattr(area.xbmc, "executebuiltin", built)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: player.radio or bool(player.getProperty("lm.last")) if condition == stays else visible(condition))
    monkeypatch.setattr(area, "wait_for", lambda ready: ready())
    area.area_library.once = lambda act: act()
    return area, player


@pytest.mark.parametrize("row,shown", [(0, 0), (12, 12), (15, 15), (119, 118)])
def test_the_cross_removes_its_song_and_stays_on_the_song_now_there(crossed, row, shown):
    area, player = crossed
    player.row, files = row, player.files.copy()
    area.COMMANDS["queue_remove"]("813")
    assert player.files == files[:row] + files[row + 1:]
    assert (player.row, player.focus) == (shown, "813")


def test_a_click_of_the_pointer_removes_the_song_and_leaves_the_list_its_focus(crossed):
    area, player = crossed
    player.focus, files = "50", player.files.copy()
    area.COMMANDS["queue_remove"]()
    assert player.files == files[:15] + files[16:]
    assert (player.row, player.focus) == (15, "50")


@pytest.mark.parametrize("radio,last,focus", [(False, "", "704"), (True, "", "911"), (False, "radio", "911")])
def test_the_cross_of_the_only_song_leaves_the_focus_somewhere(crossed, radio, last, focus):
    area, player = crossed
    player.files, player.at, player.row, player.radio = [player.files[0]], 0, 0, radio
    area.keep()
    if radio:
        area.music_wait()
    area.last_file().unlink(missing_ok=True)
    player.setProperty("lm.last", last)
    area.COMMANDS["queue_remove"]("813")
    assert not player.files and player.focus == focus


@pytest.fixture
def posted(crossed, monkeypatch):
    """Kodi says OK to Stop, Remove and Clear before it does them. It does them in their order, before it answers what the queue holds."""
    area, player = crossed
    act, waiting = area.kodi.call, []

    def call(method, params):
        if method in {"Player.Stop", "Playlist.Remove", "Playlist.Clear"}:
            waiting.append((method, params))
            return "OK"
        if method == "Playlist.GetItems":
            while waiting:
                act(*waiting.pop(0))
        return act(method, params)

    monkeypatch.setattr(area.kodi, "call", call)
    return area, player


def test_the_cross_stays_on_its_row_when_kodi_removes_the_song_later(posted):
    area, player = posted
    files = player.files.copy()
    area.COMMANDS["queue_remove"]("813")
    assert player.files == files[:15] + files[16:]
    assert (player.row, player.focus) == (15, "813")


def test_the_only_song_is_forgotten_when_kodi_stops_it_later(posted):
    area, player = posted
    player.files, player.at, player.row = [player.files[0]], 0, 0
    area.keep()
    assert area.read_last()["file"] == player.files[0]
    area.COMMANDS["queue_remove"]("813")
    assert not player.files and not player.audio
    assert not area.read_last() and not area.session_file().exists()
    assert player.focus == "704"


def test_ok_on_the_cross_is_no_repeat_of_itself(crossed):
    """OK has come through once() on its way to the button, by queue_select. A second one would take the same press for its repeat."""
    area, player = crossed
    area.area_library.once = lambda act: None
    area.COMMANDS["queue_remove"]("813")
    assert len(player.files) == 119


@pytest.mark.parametrize("button", ["50", "813", "811", "812"])
def test_the_menu_of_a_row_opens_from_the_row_and_its_buttons(crossed, monkeypatch, button):
    area, player = crossed
    player.focus, sheets = button, []
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *args, **how: sheets.append(args[1]), raising=False)
    monkeypatch.setattr(area.music, "sheet", lambda *args, **how: ("", []))
    monkeypatch.setattr(area, "say", lambda: {})
    area.open_menu("queue")
    assert sheets == ["sheet"] and player.getProperty("lm.menu.button") == button


def test_the_next_folder_waits_for_a_database_that_is_still_compacted(scanned_music):
    """Kodi tells of the end of a clean first and swallows a scan until it has compacted the database."""
    scanned_music.roots = ("/first/", "/second/")
    scanned_music.area.refresh()
    scanned_music.steps = [{SCANS}] * 1600 + [set()]
    assert scanned_music.scan_ends() and scanned_music.done[-1][0] == "/second/" and scanned_music.done[-1][1] >= 1600, "40 s"


def test_the_labels_of_many_rows_are_named_for_some_rows_at_a_time_before_they_are_asked(music_area, monkeypatch):  # see kodi.name_labels
    area, _ = music_area
    named, times, rows = set(), [], 120

    def name_labels(labels):
        some = list(labels)
        assert len(some) <= 100, "one condition takes no more, see kodi.NAMED_AT_ONCE"
        times.append(1)
        named.update(some)

    def label(name):
        if ".ListItemAbsolute(" not in name or name.endswith("(0).Label"):
            return {f"Container({area.ROWS}).NumItems": str(rows), "Container.FolderPath": "/songs/"}.get(name, "")
        assert name in named, name
        return "/songs/a.mp3" if name.endswith("FileNameAndPath") else "x"
    monkeypatch.setattr(area, "label", label)
    monkeypatch.setattr(area.kodi, "name_labels", name_labels)
    assert len(area.listed_songs()) == rows and len(times) == 6
    times.clear()
    assert area.page_album() == (True, True) and times
