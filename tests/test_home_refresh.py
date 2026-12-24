"""Refresh on Home looks for new files, video and music alike, and only when somebody asks for it."""
import importlib
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_kodi_skin_queue_edits import music_area  # noqa: F401

TIMERS = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/home/timers.xml"
VIDEO, MUSIC = "Library.IsScanningVideo", "Library.IsScanningMusic"


@pytest.fixture
def home(music_area, monkeypatch):  # noqa: F811
    """Kodi whose scans last some seconds; `log` has the scans and the rows in their order."""
    music, _ = music_area
    area = importlib.import_module(f"{music.__package__}.area_home")
    state = SimpleNamespace(area=area, music=music, log=[], left={}, flags=set(), roots=(), props={}, refuses=set())

    def begin(kind, what, seconds):
        state.log.append(what)
        state.left[kind] = seconds

    def call(method, params):
        assert method == "AudioLibrary.Scan"
        if params.get("directory") in state.refuses:
            return {}
        begin(MUSIC, f"scan {params.get('directory', 'music')}", 5)
        return "OK"

    def wait(seconds):
        for kind in [kind for kind, left in state.left.items() if left > 0]:
            state.left[kind] -= seconds
            if state.left[kind] <= 0 and kind == MUSIC:
                music.music_scanned()
        return False

    window = SimpleNamespace(getProperty=lambda name: state.props.get(name, ""), setProperty=state.props.__setitem__, clearProperty=lambda name: state.props.pop(name, None))
    monkeypatch.setattr(area.kodi, "home", lambda: window)
    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "spoken", lambda: "en", raising=False)
    monkeypatch.setattr(area.kodi, "read", None, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: state.left.get(condition, 0) > 0 or condition in state.flags)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: begin(VIDEO, command, 3))
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: "")
    monkeypatch.setattr(area.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=wait, abortRequested=lambda: False), raising=False)
    monkeypatch.setattr(area.library_folders, "load", lambda: {})
    monkeypatch.setattr(music.library_folders, "selected", lambda name: state.roots)
    monkeypatch.setattr(area.continue_watching, "collect", lambda *_: [])
    monkeypatch.setattr(area.backdrops, "bake", lambda *_: (0, 0))
    monkeypatch.setattr(music, "newest", lambda limit: state.log.append("albums read") or [])
    monkeypatch.setattr(area, "show_row", lambda name, rows: None)
    return state


def scans(home):
    return [entry for entry in home.log if entry != "albums read"]


def test_refresh_scans_video_and_music_and_shows_the_albums_after_that(home):
    home.area.refresh("all")
    assert home.log[:2] == ["UpdateLibrary(video)", "scan music"]
    assert home.log[-1] == "albums read" and not any(left > 0 for left in home.left.values())


def test_refresh_scans_each_chosen_music_folder(home):
    home.roots = ("/songs/", "/more/")
    home.area.refresh("all")
    assert scans(home) == ["UpdateLibrary(video)", "scan /songs/", "scan /more/"] and home.log[-1] == "albums read"


def test_music_that_kodi_does_not_scan_does_not_hold_refresh(home):
    home.roots, home.refuses = ("/gone/",), {"/gone/"}
    home.area.refresh("all")
    assert home.log == ["UpdateLibrary(video)", "albums read"]


def test_music_hidden_on_home_is_not_scanned(home):
    home.flags.add("Skin.HasSetting(hide_music)")
    home.area.refresh("all")
    assert home.log == ["UpdateLibrary(video)"]


@pytest.mark.parametrize("running, begun", [(VIDEO, "scan music"), (MUSIC, "UpdateLibrary(video)")])
def test_a_scan_that_runs_is_not_begun_again(home, running, begun):
    home.left[running] = 4
    home.area.refresh("all")
    assert scans(home) == [begun] and home.log[-1] == "albums read"


def test_the_end_of_a_scan_begins_no_other_one(home):
    """The timer runs when any scan of films ends. With "all" it would start the next scan, whose end starts another one."""
    timer = next(node for node in ET.parse(TIMERS).getroot() if node.findtext("name") == "lm_library_scanned")
    command, _, value = timer.findtext("onstop").replace("LexMedia(", "").replace(")", "").partition(",")
    assert command == "refresh" and value
    home.area.refresh(value)
    assert home.log == ["albums read"]
