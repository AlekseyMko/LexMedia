import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area


@pytest.mark.parametrize("parent", [False, True])
def test_sort_waits_for_first_folder_not_parent(music_area, monkeypatch, parent):
    area, _ = music_area
    labels = {"Container(50).ListItemAbsolute(0).Label": ".." if parent else "Album",
              f"Container(50).ListItemAbsolute({int(parent)}).Property(order)": "name,desc"}
    monkeypatch.setattr(area, "label", lambda field: labels.get(field, ""))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *args: None)
    monkeypatch.setattr(area, "give_focus", lambda *_: None)
    results = []
    monkeypatch.setattr(area, "wait_for", lambda ready: results.append(ready()))
    area.rearrange(field="name", descending=True)
    assert results == [True]


@pytest.mark.parametrize("control", ["50", "51"])
def test_parent_selection_releases_service_before_loading_parent(music_area, monkeypatch, control):
    area, _ = music_area
    actions = []
    monkeypatch.setattr(area, "label", lambda field: {"System.CurrentControlID": control,
                        "Container.FolderPath": "/music/"}.get(field, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda field: field == "ListItem.IsParentFolder")
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *args: actions.append(args))
    area.select_row()
    assert actions == [("Action(ParentDir)",)]


@pytest.mark.parametrize("parent", [False, True])
@pytest.mark.parametrize("tagged", [False, True])
def test_parent_item_does_not_replace_last_song(music_area, monkeypatch, parent, tagged):
    area, _ = music_area
    labels = {"Container(51).NumItems": "2", "Container.FolderPath": area.tag_music.SONGS if tagged else "/music/"}
    if parent:
        labels["Container(51).ListItemAbsolute(0).Label"] = ".."
    for index in (0, 1):
        prefix = f"Container(51).ListItemAbsolute({index + int(parent)})"
        labels[prefix + ".FileNameAndPath"] = f"/music/{index}.mp3"
        labels[prefix + ".DBID"] = str(index + 1)
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    assert area.listed() == ["/music/0.mp3", "/music/1.mp3"]


def test_held_escape_moves_once_and_accepts_a_second_tap(music_area, monkeypatch):
    area, _ = music_area
    calls = []
    monkeypatch.setattr(area, "label", lambda name: "/music/" if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area.xbmc, "executebuiltin", calls.append)
    clock = iter([1, 1.001, 1.023, 1.069, 1.103, 1.153, 1.187, 1.283, 1.283, 1.284, 1.417, 1.417, 1.56, 1.56, 1.56, 1.56, 1.8])
    monkeypatch.setattr(area, "time", type("Clock", (), {"monotonic": clock.__next__}))
    for _ in range(16):
        area.music_back()
    assert calls == ["Action(ParentDir)"]
    area.music_back()
    assert calls == ["Action(ParentDir)"] * 2


def test_native_grid_menu_and_song_after_shuffle(music_area, monkeypatch):
    area, player = music_area
    player.setProperty("lm.page.title", "Music")
    player.setProperty("lm.page.path", "/music/")
    calls = []
    monkeypatch.setattr(area, "label", lambda name: {"System.CurrentControlID": "50", "Container.FolderPath": "/music/"}.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: name in {
        "Control.IsVisible(50) + Container.HasFolders", "Playlist.IsRandom(music)"})
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda action, *args: calls.append(action))
    monkeypatch.setattr(area, "remember_source", lambda title, folder: calls.append(title))
    area.open_menu()
    area.select_row()
    assert calls == ["Action(ContextMenu)", "PlayerControl(RandomOff)", "Music", "Action(Select)"]


@pytest.mark.parametrize("path,control,condition,action", [
    ("/music/rock/", 601, "", "ParentDir"),
    ("/music/", 50, "", "ParentDir"),
    ("/music/", 51, "quick", "Back"),
    ("/music/", 9000, "", "Back"),
    ("/music/", 52, "", "Back"),
    ("/music/", 604, "station", "Back"),
    ("plugin://script.lexmedia/albums/", 50, "", "Back"),
    ("plugin://script.lexmedia/albums?path=%2Fmusic%2F", 50, "", "ParentDir"),
])
def test_escape_leaves_only_the_open_folder(music_area, monkeypatch, path, control, condition, action):
    area, player = music_area
    calls = []
    if condition == "station":
        player.setProperty("lm.station.open", path)
    monkeypatch.setattr(area, "label", lambda name: {"System.CurrentControlID": str(control),
                                                    "Container.FolderPath": path}.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: "quick_jumps" in name and condition == "quick")
    monkeypatch.setattr(area.xbmc, "executebuiltin", calls.append, raising=False)
    area.music_back()
    assert calls == [f"Action({action})"]


def test_back_jumps_to_the_top_by_the_same_rule_as_the_skin(music_area, monkeypatch):
    """The first entry below "Back" counts as the top of a later page, with and without the optional key map."""
    area, _ = music_area
    asked = []
    monkeypatch.setattr(area, "label", lambda name: "51" if name == "System.CurrentControlID" else "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: asked.append(name) or False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda *_: None)
    area.music_back()
    includes = (Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/music/includes.xml").read_text(encoding="utf-8")
    assert f'<expression name="lm_quick_folder">{asked[0]}</expression>' in includes
    assert "String.IsEmpty(Container(51).ListItemNoWrap(-1).Property(back))" in asked[0]


@pytest.mark.parametrize("mode", ["ordered", "shuffled"])
def test_mixed_grid_plays_whole_folder(music_area, monkeypatch, mode):
    area, _ = music_area
    calls = []
    monkeypatch.setattr(area, "label", lambda name: "/music/" if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: name == "Control.IsVisible(50) + Container.HasFolders")
    monkeypatch.setattr(area, "listed", lambda: ["/music/loose.mp3"])
    monkeypatch.setattr(area, "music_rows", lambda: range(1))
    monkeypatch.setattr(area, "queue_up", lambda *args, **kwargs: pytest.fail("Skipped subfolders"))
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)))
    area.play(mode)
    assert calls == [("Player.Open", {"item": {"directory": "/music/", "media": "music", "recursive": True},
                                      "options": {"shuffled": True, "resume": True} if mode == "shuffled" else {"shuffled": False}})]


@pytest.fixture(params=["folder", "page:"])
def album_page(request, music_area, monkeypatch):
    """The folder of the playing song, opened with Album from the playing screen, or the recordings of the playing station with Info."""
    area, home = music_area
    seen = SimpleNamespace(area=area, home=home, folder="/music/rock/", audio=True, calls=[])
    labels = {f"Container({area.SHEET_LIST}).ListItem.Property(choice)": request.param, "System.CurrentControlID": "601"}
    monkeypatch.setattr(area, "label", lambda name: seen.folder if name == "Container.FolderPath" else labels.get(name, ""))
    monkeypatch.setattr(area, "playing_folder", lambda: "/music/rock")
    monkeypatch.setattr(area, "station_page", lambda _: "/music/rock/")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda name: name == "Window.IsActive(musicplaylist)" or name == "Player.HasAudio" and seen.audio)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda action, *_: seen.calls.append(action))
    area.pick()
    assert seen.calls.pop() == 'ActivateWindow(Music,"/music/rock/",return)'
    seen.calls.clear()
    return seen


def pressed_back(page):
    page.area.LAST_MUSIC_BACK = None
    page.area.music_back()
    return page.calls.pop()


def test_back_after_album_returns_to_the_playing_screen_once(album_page):
    """Music may already lie below the playing screen; Kodi then drops that screen from its history and Back would end on Home."""
    station = album_page.home.getProperty("lm.station.open")
    assert pressed_back(album_page) == "ActivateWindow(MusicPlaylist)"
    assert pressed_back(album_page) == ("Action(Back)" if station else "Action(ParentDir)")


@pytest.mark.parametrize("folder,audio", [("/music/rock/live/", True), ("/music/rock/", False)])
def test_back_after_album_goes_up_from_another_folder_or_without_music(album_page, folder, audio):
    album_page.home.clearProperty("lm.station.open")
    album_page.folder, album_page.audio = folder, audio
    assert pressed_back(album_page) == "Action(ParentDir)"


def test_a_station_opened_from_another_page_does_not_lead_to_the_playing_screen(album_page, monkeypatch):
    monkeypatch.setattr(album_page.area.xbmc, "getCondVisibility", lambda name: name == "Player.HasAudio")
    album_page.area.open_station("x")
    assert pressed_back(album_page) == "Action(Back)"


def test_leaving_music_forgets_that_album_was_opened_from_the_playing_screen(skin_built):
    window = ET.parse(skin_built / "xml/MyMusicNav.xml")
    assert "ClearProperty(lm.now.opened,home)" in [action.text for action in window.findall("onunload") if not action.get("condition")]
