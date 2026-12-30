"""Refresh on Home looks for new files, video and music alike. The end of a scan shows them and never starts another one."""
import importlib
import sys
import time
from threading import Barrier, Thread
from types import ModuleType, SimpleNamespace

import pytest
from fake_kodi_library import libraries_are
from test_kodi_skin_queue_edits import music_area  # noqa: F401

VIDEO, MUSIC = "Library.IsScanningVideo", "Library.IsScanningMusic"


@pytest.fixture
def home(music_area, monkeypatch):  # noqa: F811
    """Kodi and the service: `scan_ends` lets Kodi tell the end of its scans until none runs. `log` has the scans and what is shown."""
    music, _ = music_area
    package = music.__package__
    area = importlib.import_module(f"{package}.area_home")
    state = SimpleNamespace(area=area, log=[], scans=[], flags={"Skin.HasSetting(home_per_library)"}, roots=(), refuses=set(), skin="skin.lexmedia")

    def begin(library, what):
        state.log.append(what)
        state.scans.append(library)
        state.listener.onScanStarted(library)

    def call(method, params):
        if method in ("VideoLibrary.GetMovies", "VideoLibrary.GetTVShows"):
            return {}
        assert method == "AudioLibrary.Scan"
        if params.get("directory") in state.refuses:
            return {}
        begin("music", f"scan {params.get('directory', 'music')}")
        return "OK"

    running = lambda condition: condition == VIDEO and "video" in state.scans or condition == MUSIC and "music" in state.scans
    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "skin_strings", lambda names: {f"Skin.String({name})": area.xbmc.getInfoLabel(f"Skin.String({name})") for name in names}, raising=False)
    monkeypatch.setattr(area.kodi, "read", None, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: running(condition) or condition in state.flags)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: begin("video", command))
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: "")
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: False, waitForAbort=lambda _=0: False), raising=False)
    monkeypatch.setattr(area.xbmc, "getSkinDir", lambda: state.skin, raising=False)
    monkeypatch.setattr(music.library_folders, "selected", lambda name: state.roots)
    libraries_are(monkeypatch, area)
    monkeypatch.setattr(area.backdrops, "bake", lambda *_: (0, 0, []))
    monkeypatch.setattr(area, "show_row", lambda name, rows: state.log.append(f"row {name}"))
    monkeypatch.setattr(music, "newest", lambda limit: [])

    monkeypatch.setitem(sys.modules, f"{package}.main", ModuleType("main"))
    monkeypatch.setitem(sys.modules, f"{package}.artcache", SimpleNamespace(Schedule=lambda: None))
    monkeypatch.setattr(sys.modules[f"{package}.area_library"], "invalidate_trees", lambda: None, raising=False)
    with monkeypatch.context() as patch:
        patch.setattr(area.xbmc, "Monitor", object)
        module = importlib.import_module(f"{package}.listener")
        listener = module.Listener()
    monkeypatch.setattr(module, "art_enabled", lambda: False)
    commands = {**area.COMMANDS, **music.COMMANDS}
    monkeypatch.setattr(listener, "start", lambda arguments: commands[arguments[0]](*(arguments[1:] or [""])))

    def scan_ends():
        for _ in range(10):
            if not state.scans:
                return
            listener.onScanFinished(state.scans.pop(0))
        raise AssertionError("the scans never end")

    state.scan_ends, state.listener = scan_ends, listener
    return state


def scans(home):
    return [entry for entry in home.log if not entry.startswith("row ")]


def test_refresh_scans_video_and_music_once_and_shows_what_is_new(home):
    home.area.refresh("all")
    assert home.log == ["UpdateLibrary(video)", "scan music"]
    home.scan_ends()
    assert scans(home) == ["UpdateLibrary(video)", "scan music"]
    assert home.log[2:] == ["row continue", "row albums", "row albums"]


def test_refresh_scans_each_chosen_music_folder(home):
    home.roots, home.refuses = ("/songs/", "/gone/", "/more/"), {"/gone/"}
    home.area.refresh("all")
    home.scan_ends()
    assert scans(home) == ["UpdateLibrary(video)", "scan /songs/", "scan /more/"]
    assert home.log[-1] == "row albums" and home.log.count("row albums") == 2, "once after the films and once after the last folder"


def test_music_that_is_hidden_is_not_scanned_and_has_no_row_of_albums(home, monkeypatch):
    rows = {}
    monkeypatch.setattr(home.area.area_music, "newest", lambda limit: [{"label": "Blue"}])
    monkeypatch.setattr(home.area, "show_row", rows.__setitem__)
    home.area.show_albums()
    assert len(rows["albums"]) == 2, "the album and the way to all"
    libraries_are(monkeypatch, home.area, hidden={"hide_music"})
    home.area.refresh("all")
    home.scan_ends()
    assert scans(home) == ["UpdateLibrary(video)"] and rows["albums"] == []


@pytest.mark.parametrize("running, begun", [("video", "scan music"), ("music", "UpdateLibrary(video)")])
def test_a_scan_that_runs_is_not_begun_again(home, running, begun):
    home.scans.append(running)
    home.area.refresh("all")
    assert home.log == [begun]


@pytest.mark.parametrize("library, shown", [("video", ["row continue", "row albums"]), ("music", ["row albums"])])
def test_a_scan_that_somebody_else_began_shows_what_is_new_and_begins_none(home, library, shown):
    home.scans.append(library)
    home.scan_ends()
    assert home.log == shown


def test_a_cleaned_library_shows_what_is_left(home):
    home.listener.onCleanFinished("video")
    assert home.log == ["row continue", "row albums"]
    home.listener.onCleanStarted("music")
    home.listener.onCleanFinished("music")
    assert len(home.log) == 2 and not home.area.area_music.SCAN_RUNS.is_set()


def waits(home):
    return bool(home.area.kodi.home().getProperty("lm.music.scan.next"))


def test_a_chosen_folder_waits_for_the_end_of_a_clean_and_is_not_passed_over(home, monkeypatch):
    """An add-on can clean the library as soon as a scan is over. Kodi says OK to a scan then, and does nothing."""
    home.roots = ("/songs/", "/more/")
    home.area.refresh("all")
    home.listener.onScanFinished(home.scans.pop(0))
    load_anew = home.area.area_music.load_anew

    def cleans():
        load_anew()
        monkeypatch.setattr(home.area.area_music, "load_anew", load_anew)
        home.scans.append("music")
        home.listener.onCleanStarted("music")

    monkeypatch.setattr(home.area.area_music, "load_anew", cleans)
    home.listener.onScanFinished(home.scans.pop(0))
    assert scans(home) == ["UpdateLibrary(video)", "scan /songs/"] and waits(home)
    home.scans.clear()
    home.listener.onCleanFinished("music")
    assert scans(home)[1:] == ["scan /songs/", "scan /more/"] and waits(home)
    home.scan_ends()
    assert scans(home)[1:] == ["scan /songs/", "scan /more/"] and not waits(home)


def test_a_clean_that_ends_under_another_skin_leaves_no_folder_waiting(home):
    home.roots = ("/songs/", "/more/")
    home.area.refresh("all")
    home.skin = "skin.estuary"
    home.listener.onCleanFinished("music")
    assert not waits(home) and scans(home) == ["UpdateLibrary(video)", "scan /songs/"]


@pytest.mark.parametrize("at", [0, 1])
def test_a_scan_that_kodi_never_begins_leaves_no_folder_waiting(home, monkeypatch, at):
    """Without its music database Kodi says OK and tells of no scan. No other folder is asked for either: were it only late, that would stop it."""
    home.roots, call, asked = ("/songs/", "/more/", "/last/"), home.area.kodi.call, []

    def never(method, params):
        if method != "AudioLibrary.Scan" or params["directory"] != home.roots[at]:
            return call(method, params)
        asked.append(params["directory"])
        return "OK"

    monkeypatch.setattr(home.area.kodi, "call", never)
    home.area.refresh("all")
    home.scan_ends()
    assert asked == [home.roots[at]] and scans(home)[1:] == ["scan /songs/"][:at] and not waits(home)
    monkeypatch.setattr(home.area.kodi, "call", call)
    home.area.refresh("all")
    home.scan_ends()
    assert scans(home)[-3:] == ["scan /songs/", "scan /more/", "scan /last/"]


def test_a_scan_that_waits_in_kodi_keeps_its_place(home, monkeypatch):
    home.roots = ("/songs/", "/more/")
    call = home.area.kodi.call
    monkeypatch.setattr(home.area.kodi, "call", lambda method, params: home.scans.append("music") or "OK")
    home.area.area_music.scan()
    assert waits(home)
    monkeypatch.setattr(home.area.kodi, "call", call)
    home.listener.onScanStarted("music")
    home.scan_ends()
    assert scans(home) == ["scan /more/"] and not waits(home)


def test_two_ends_that_are_heard_together_ask_for_the_next_folder_once(home, monkeypatch):
    """As of a scan and of a short clean right after it."""
    music = home.area.area_music
    home.roots = ("/songs/", "/more/")
    home.area.refresh("all")
    home.scans.clear()
    music.scan_ended()
    monkeypatch.setattr(music, "load_anew", Barrier(2).wait)
    monkeypatch.setattr(music.library_folders, "selected", lambda name: time.sleep(.1) or home.roots)
    threads = [Thread(target=music.music_scanned) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert scans(home) == ["UpdateLibrary(video)", "scan /songs/", "scan /more/"]


def test_home_is_known_to_be_empty_only_after_the_albums_were_looked_for(home, monkeypatch):
    window = SimpleNamespace(getProperty=lambda name: "", clearProperty=lambda name: None, setProperty=lambda name, value: home.log.append((name, value)))
    monkeypatch.setattr(home.area.kodi, "home", lambda: window)
    home.area.refresh()
    assert home.log.index("row albums") < home.log.index(("lm.albums.listed", "1"))
    home.log.clear()
    home.area.refresh("list")
    assert ("lm.albums.listed", "1") not in home.log


def test_the_rows_wait_while_another_skin_is_on(home):
    home.skin = "skin.estuary"
    home.scans += ["video", "music"]
    home.scan_ends()
    assert not home.log
