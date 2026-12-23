"""Kodi for Windows names a local folder C:\\Music\\ and a file C:\\Music\\a.mp3; sources over the network keep their slashes."""
import ntpath
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import category_paths, music, tag_music  # noqa: E402

WINDOWS = SimpleNamespace(path=ntpath, sep="\\", altsep="/", pardir="..")


@pytest.fixture
def areas():
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_library, area_music, area_settings, prompt
        yield SimpleNamespace(library=area_library, music=area_music, prompt=prompt, settings=area_settings)


@pytest.fixture
def sent(areas, monkeypatch):
    commands = []
    for area in (areas.library, areas.music, areas.prompt, areas.settings):
        monkeypatch.setattr(area, "xbmc", Mock(executebuiltin=lambda command, wait=False: commands.append(command), getCondVisibility=lambda condition: True))
    return commands


@pytest.mark.parametrize("path, folder", [
    ("C:\\Music", "C:\\Music\\"), ("C:\\Music\\", "C:\\Music\\"), ("D:\\", "D:\\"), ("\\\\server\\share\\Music", "\\\\server\\share\\Music\\"),
    ("/music", "/music/"), ("/music/AC\\DC", "/music/AC\\DC/"), ("smb://server/Music", "smb://server/Music/")])
def test_a_folder_ends_with_the_separator_of_its_path(path, folder):
    assert music.slash(path) == folder
    assert category_paths.roots([path]) == [folder]


def test_a_windows_folder_ends_with_one_separator():
    assert music.slash("C:\\Music\\Jazz\\/") == "C:\\Music\\Jazz\\"


@pytest.mark.parametrize("path, name", [
    ("C:\\Films\\Film.mkv", "Film.mkv"), ("C:\\Films/Film.mkv", "Film.mkv"), ("/films/AC\\DC.mkv", "DC.mkv"),
    ("smb://server/films/Film.mkv", "Film.mkv"), ("Film.mkv", "Film.mkv")])
def test_the_name_of_a_file_starts_where_kodi_starts_it(path, name):
    assert category_paths.file_name(path) == name


@pytest.mark.parametrize("path, title", [
    ("\\\\nas\\music\\", "\\\\nas\\music"), ("D:\\", "D:"), ("\\\\nas\\music\\Jazz\\", "Jazz"), ("C:\\Music\\Джаз\\", "Джаз")])
def test_a_share_and_a_drive_have_a_title(monkeypatch, path, title):
    monkeypatch.setattr(music, "os", WINDOWS)
    assert music.path_title(path) == title


@pytest.mark.parametrize("path, network", [
    ("\\\\nas\\music\\", True), ("smb://nas/music/", True), ("C:\\Music\\", False), ("/music/", False), ("plugin://plugin.audio.x/", False)])
def test_a_shared_folder_can_fail_to_open_like_any_network_source(areas, path, network):
    assert areas.music.network_source(path) == (path if network else "")


def test_the_skin_hands_paths_to_kodi_escaped():
    """Kodi drops a backslash and splits at a comma in a plain value: \\\\nas\\A.mkv and I, Robot.mkv would never equal the playing file."""
    plain = re.compile(r"SetProperty\([^)]*\$INFO\[[^\]]*(?:File|Path|Folder)[^\]]*\]")
    areas_of_the_skin = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas"
    found = [f"{file.name}: {call}" for file in sorted(areas_of_the_skin.rglob("*.xml")) for call in plain.findall(file.read_text(encoding="utf-8"))]
    assert found == []


def test_back_climbs_through_the_folders_of_a_drive():
    assert music.folder_chain("C:\\Music\\Jazz\\1959\\", ["C:\\Music\\"]) == ["C:\\Music\\", "C:\\Music\\Jazz\\", "C:\\Music\\Jazz\\1959\\"]


def test_a_recording_folder_on_a_drive_belongs_to_its_station():
    assert music.roots_of("", ["C:\\Music\\"]) == ("C:\\Music\\Radio\\",)
    assert music.station_of("C:\\Music\\Radio\\Jazz FM\\", {}, ["C:\\Music\\Radio\\"]) == "Jazz FM"


def test_music_folders_of_a_drive_are_the_cards_of_the_folders_tab(areas, monkeypatch):
    asked = []
    monkeypatch.setattr(areas.music, "os", WINDOWS)
    monkeypatch.setattr(music, "os", WINDOWS)
    monkeypatch.setattr(areas.music, "say", lambda: music.texts("en"))
    monkeypatch.setattr(areas.music, "native_music_files", lambda folder, properties: asked.append(folder) or [
        {"file": "C:\\Music\\Jazz\\", "filetype": "directory"}, {"file": "C:\\Music\\.hidden\\", "filetype": "directory"},
        {"file": "C:\\Music\\Русский альбом\\", "filetype": "directory"}, {"file": "C:\\Music\\song.mp3", "filetype": "file"}])
    tiles = areas.music.native_root_tiles(["C:\\Music\\"])
    assert asked == ["C:\\Music\\"]
    assert [(tile["label"], tile["path"]) for tile in tiles] == [("Jazz", "C:\\Music\\Jazz\\"), ("Music", "C:\\Music\\"), ("Русский альбом", "C:\\Music\\Русский альбом\\")]


def test_library_songs_of_a_drive_follow_the_selected_folders(monkeypatch):
    monkeypatch.setattr(tag_music, "os", WINDOWS)
    songs = [{"file": file} for file in ("C:\\Books\\1.mp3", "C:\\Music\\.trash\\2.mp3", "C:\\Music\\Jazz\\3.mp3", "http://server/Audio/4")]
    assert tag_music.scoped_songs(songs, ("C:\\Music\\",), ("C:\\Books\\",)) == songs[2:]


@pytest.mark.parametrize("file, folders", [
    ("C:\\Music\\a.mp3", {"C:\\Music\\"}), ("C:\\Music\\\\x\\a.mp3", {"C:\\Music\\\\x\\", "C:\\Music\\x\\"}), ("\\\\server\\share\\a.mp3", {"\\\\server\\share\\"}),
    ("smb://server/Music/a.mp3", {"smb://server/Music/"}), ("smb://server/Music//x/a.mp3", {"smb://server/Music//x/", "smb://server/Music/x/"}),
    ("http://server/Audio/7/stream?at=/x/y", {"http://server/Audio/7/", "http://server/Audio/7/stream?at=/x/"})])
def test_the_library_is_asked_for_the_folder_of_a_file_as_it_spells_it(monkeypatch, file, folders):
    monkeypatch.setattr(tag_music, "os", WINDOWS)
    assert tag_music.folders_of([file]) == folders


def test_similar_films_are_asked_for_by_the_name_of_the_file(areas, monkeypatch):
    kept = {}
    film = {"title": "A", "file": "C:\\Films\\A\\A (2020).mkv"}
    monkeypatch.setattr(areas.library, "put", kept.__setitem__)
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: {"movies": [film]})
    monkeypatch.setattr(areas.library.titles, "similar", lambda *args: [film])
    areas.library.describe_similar({}, "movie")
    assert kept["p.similar"] == areas.library.library.address("movies", [{"field": "filename", "operator": "is", "value": ["A (2020).mkv"]}])


def test_a_film_read_anew_is_found_by_the_name_of_its_file(areas, monkeypatch):
    file, asked = "C:\\Films\\A\\A (2020).mkv", []
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: asked.append(params["filter"]["value"]) or {"movies": [{"movieid": 9, "file": file}]})
    assert areas.library.relocated({"file": file}) == 9
    assert asked == ["A (2020).mkv"]


@pytest.mark.parametrize("path, written", [
    ("C:\\Music\\Jazz\\", '"C:\\\\Music\\\\Jazz\\\\"'), ("\\\\server\\share\\", '"\\\\\\\\server\\\\share\\\\"'), ("/music/7\" singles/", '"/music/7\\" singles/"'), ("/music/", '"/music/"')])
def test_kodi_gets_the_whole_path_of_a_folder_to_open(areas, sent, monkeypatch, path, written):
    monkeypatch.setattr(areas.music, "station_page", lambda name: path)
    monkeypatch.setattr(areas.music, "tell", Mock())
    areas.music.open_station("x")
    assert sent == [f"ActivateWindow(Music,{written},return)"]


def test_a_film_on_a_shared_folder_starts(areas, sent, monkeypatch):
    monkeypatch.setattr(areas.library, "put", Mock())
    monkeypatch.setattr(areas.library, "remember_focus", Mock())
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: {"moviedetails": {"file": "\\\\server\\films\\A.mkv"}})
    areas.library.play_title("movie", 1, True)
    assert sent == ['PlayMedia("\\\\\\\\server\\\\films\\\\A.mkv",resume)']


def test_the_next_episode_on_a_shared_folder_starts(areas, sent, monkeypatch):
    monkeypatch.setattr(areas.prompt, "get", {"": "next", ".file": "\\\\server\\shows\\2.mkv", ".playlist": ""}.get)
    monkeypatch.setattr(areas.prompt, "withdraw", Mock())
    monkeypatch.setattr(areas.prompt.video_sleep, "blocks_next", lambda: False)
    asked = []
    monkeypatch.setattr(areas.prompt.kodi, "call", lambda method, params: asked.append((method, params["item"])))
    areas.prompt.press()
    assert asked == [("Player.Open", {"file": "\\\\server\\shows\\2.mkv"})] and sent == []


def test_a_setting_keeps_a_value_that_ends_with_a_backslash(areas, sent):
    areas.settings.apply({"how": "skin", "kind": "text", "name": "music_root"}, "C:\\Music\\")
    assert sent == ['Skin.SetString(music_root,"C:\\\\Music\\\\")']


def test_titles_of_two_lines_are_known_by_the_name_of_the_file(areas, monkeypatch):
    kept = {}
    monkeypatch.setattr(areas.library, "put", kept.__setitem__)
    monkeypatch.setattr(areas.library, "skin_string", lambda name: "1")
    monkeypatch.setattr(areas.library.wrap, "faces", lambda: {"Regular": SimpleNamespace(widths={})})
    monkeypatch.setattr(areas.library.wrap, "Face", lambda widths: SimpleNamespace(width=lambda *args: 999))
    monkeypatch.setattr(areas.library.kodi, "call", lambda method, params: {"movies": [{"title": "Film", "file": "C:\\Films\\Film.mkv"}]} if method.endswith("GetMovies") else {})
    areas.library.two_lines()
    assert kept["two.rail"] == "Film.mkv"
